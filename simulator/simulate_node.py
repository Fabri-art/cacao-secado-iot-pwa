#!/usr/bin/env python3
"""Simulador realista del nodo IoT ESP32 para secado de cacao (San Martín, Perú).

Modos soportados (--mode):
  - online:         Envía lecturas cada 5 s (o --interval) con sync_mode="ONLINE".
  - offline-burst:  Simula 60 min sin conexión (6 lecturas cada 10 min con
                    sync_mode="OFFLINE_BATCH"), las persiste en simulator/sd_queue.jsonl
                    y las envía en ráfaga al backend.
  - duplicate-test: Reenvía exactamente el último lote de simulator/sd_queue.jsonl
                    para validar la idempotencia del backend (100% duplicados ignorados).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random
import sys
import time
from typing import Any
import uuid

import requests

DEFAULT_API_URL = "http://localhost:8000"
DEFAULT_NODE_ID = "ESP32-TARAPOTO-01"
DEFAULT_LOT_CODE = "LOTE-CACAO-2026-01"
DEFAULT_QUEUE_PATH = Path(__file__).resolve().parent / "sd_queue.jsonl"

# Rangos climáticos realistas para Tarapoto, San Martín (Perú)
TEMP_MIN_C = 25.0
TEMP_MAX_C = 35.0
HUMIDITY_MIN_PCT = 55.0
HUMIDITY_MAX_PCT = 86.0
RAIN_MM_PER_TIP = 0.3


class TarapotoClimateGenerator:
    """Genera variaciones suaves y realistas de temperatura, humedad y lluvia."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self._temperature_c = round(self._rng.uniform(28.5, 32.5), 2)
        self._humidity_pct = round(self._rng.uniform(60.0, 74.0), 2)

    def next_reading(
        self,
        *,
        node_id: str,
        lot_code: str,
        captured_at: datetime,
        sync_mode: str,
    ) -> dict[str, Any]:
        # Variación gradual de temperatura y humedad dentro de los rangos de Tarapoto
        temp_delta = self._rng.uniform(-1.2, 1.2)
        hum_delta = self._rng.uniform(-3.5, 3.5)

        self._temperature_c = round(
            max(TEMP_MIN_C, min(TEMP_MAX_C, self._temperature_c + temp_delta)), 2
        )
        self._humidity_pct = round(
            max(HUMIDITY_MIN_PCT, min(HUMIDITY_MAX_PCT, self._humidity_pct + hum_delta)), 2
        )

        # Lluvia ocasional (pluviómetro de balancín: múltiplos exactos de 0.3 mm)
        rain_chance = 0.25 if self._humidity_pct >= 75.0 else 0.10
        if self._rng.random() < rain_chance:
            rain_tips = self._rng.randint(1, 5)
        else:
            rain_tips = 0
        rain_mm = round(rain_tips * RAIN_MM_PER_TIP, 2)

        return {
            "reading_uuid": str(uuid.uuid4()),
            "node_id": node_id,
            "lot_code": lot_code,
            "temperature_c": self._temperature_c,
            "humidity_pct": self._humidity_pct,
            "rain_mm": rain_mm,
            "rain_tips": rain_tips,
            "sensor_status": "OK",
            "captured_at": captured_at.astimezone(timezone.utc).isoformat(),
            "sync_mode": sync_mode,
        }


def save_sd_queue(queue_path: Path, readings: list[dict[str, Any]]) -> None:
    """Guarda el lote en formato JSON Lines imitando la memoria microSD del ESP32."""
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("w", encoding="utf-8") as fh:
        for reading in readings:
            fh.write(json.dumps(reading, ensure_ascii=False) + "\n")


def load_sd_queue(queue_path: Path) -> list[dict[str, Any]]:
    """Lee el último lote guardado en la cola local microSD (JSONL)."""
    if not queue_path.exists():
        raise FileNotFoundError(
            f"No existe el archivo de cola local '{queue_path}'. "
            "Ejecuta primero '--mode offline-burst'."
        )

    readings: list[dict[str, Any]] = []
    with queue_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                readings.append(json.loads(stripped))

    if not readings:
        raise ValueError(
            f"El archivo de cola local '{queue_path}' está vacío. "
            "Ejecuta primero '--mode offline-burst'."
        )
    return readings


def post_readings_batch(
    api_url: str,
    readings: list[dict[str, Any]],
    timeout_seconds: float = 10.0,
) -> dict[str, Any]:
    endpoint = f"{api_url.rstrip('/')}/api/v1/readings/batch"
    response = requests.post(
        endpoint,
        json={"readings": readings},
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    return response.json()


def run_online_mode(
    *,
    api_url: str,
    node_id: str,
    lot_code: str,
    interval_seconds: float,
    count: int | None,
) -> int:
    generator = TarapotoClimateGenerator()
    sent = 0
    mode_desc = f"{count} lecturas" if count is not None else "continuo (Ctrl+C para detener)"
    print(f"[ONLINE] Iniciando nodo {node_id} -> {api_url} ({mode_desc}, intervalo {interval_seconds}s)")

    try:
        while count is None or sent < count:
            reading = generator.next_reading(
                node_id=node_id,
                lot_code=lot_code,
                captured_at=datetime.now(timezone.utc),
                sync_mode="ONLINE",
            )
            result = post_readings_batch(api_url, [reading])
            sent += 1
            print(
                f"[ONLINE #{sent}] uuid={reading['reading_uuid']} "
                f"T={reading['temperature_c']}°C HR={reading['humidity_pct']}% "
                f"Lluvia={reading['rain_mm']}mm ({reading['rain_tips']} tips) "
                f"-> {json.dumps(result, ensure_ascii=False)}"
            )
            if count is None or sent < count:
                time.sleep(interval_seconds)
    except KeyboardInterrupt:
        print(f"\n[ONLINE] Simulación detenida por usuario tras {sent} lectura(s).")

    return 0


def run_offline_burst_mode(
    *,
    api_url: str,
    node_id: str,
    lot_code: str,
    queue_path: Path,
) -> int:
    generator = TarapotoClimateGenerator()
    now = datetime.now(timezone.utc)

    # 60 minutos sin internet: 6 lecturas escalonadas cada 10 minutos (de -50m hasta ahora)
    readings = [
        generator.next_reading(
            node_id=node_id,
            lot_code=lot_code,
            captured_at=now - timedelta(minutes=50 - i * 10),
            sync_mode="OFFLINE_BATCH",
        )
        for i in range(6)
    ]

    save_sd_queue(queue_path, readings)
    print(f"[OFFLINE-BURST] {len(readings)} lecturas guardadas en cola microSD: {queue_path}")
    for idx, r in enumerate(readings, start=1):
        print(
            f"  #{idx} captured_at={r['captured_at']} uuid={r['reading_uuid']} "
            f"T={r['temperature_c']}°C HR={r['humidity_pct']}% Lluvia={r['rain_mm']}mm"
        )

    result = post_readings_batch(api_url, readings)
    print(f"[OFFLINE-BURST] Respuesta backend: {json.dumps(result, ensure_ascii=False)}")
    return 0


def run_duplicate_test_mode(*, api_url: str, queue_path: Path) -> int:
    readings = load_sd_queue(queue_path)
    print(
        f"[DUPLICATE-TEST] Reenviando {len(readings)} lecturas exactamente desde {queue_path} "
        f"-> {api_url}"
    )
    result = post_readings_batch(api_url, readings)
    print(f"[DUPLICATE-TEST] Respuesta backend: {json.dumps(result, ensure_ascii=False)}")

    if result.get("inserted") == 0 and result.get("duplicates_ignored") == len(readings):
        print("[DUPLICATE-TEST] OK: Idempotencia confirmada (100% duplicados ignorados).")
        return 0

    print(
        "[DUPLICATE-TEST] ADVERTENCIA: Se esperaba inserted=0 y "
        f"duplicates_ignored={len(readings)}."
    )
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Simulador de nodo IoT ESP32 para monitoreo de secado de cacao (Tarapoto, Perú)."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=["online", "offline-burst", "duplicate-test"],
        help="Modo de simulación del nodo ESP32.",
    )
    parser.add_argument(
        "--api-url",
        default=DEFAULT_API_URL,
        help=f"URL base del backend FastAPI (por defecto: {DEFAULT_API_URL}).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Solo para --mode online: cantidad finita de envíos (si se omite, corre en bucle).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help="Solo para --mode online: segundos entre lecturas (por defecto: 5.0).",
    )
    parser.add_argument(
        "--node-id",
        default=DEFAULT_NODE_ID,
        help=f"Identificador del nodo IoT (por defecto: {DEFAULT_NODE_ID}).",
    )
    parser.add_argument(
        "--lot-code",
        default=DEFAULT_LOT_CODE,
        help=f"Código de lote de cacao en tendal (por defecto: {DEFAULT_LOT_CODE}).",
    )
    parser.add_argument(
        "--queue-file",
        type=Path,
        default=DEFAULT_QUEUE_PATH,
        help=f"Ruta de la cola local microSD JSONL (por defecto: {DEFAULT_QUEUE_PATH}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.count is not None and args.count <= 0:
        parser.error("--count debe ser un entero positivo.")
    if args.interval <= 0:
        parser.error("--interval debe ser mayor que 0.")

    try:
        if args.mode == "online":
            return run_online_mode(
                api_url=args.api_url,
                node_id=args.node_id,
                lot_code=args.lot_code,
                interval_seconds=args.interval,
                count=args.count,
            )
        if args.mode == "offline-burst":
            return run_offline_burst_mode(
                api_url=args.api_url,
                node_id=args.node_id,
                lot_code=args.lot_code,
                queue_path=args.queue_file,
            )
        return run_duplicate_test_mode(
            api_url=args.api_url,
            queue_path=args.queue_file,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except requests.RequestException as exc:
        print(f"[ERROR HTTP] No se pudo comunicar con {args.api_url}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
