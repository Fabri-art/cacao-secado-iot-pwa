# CacaoSecado San Martín — Sistema IoT + PWA Offline-First (UPeU)

Sistema de apoyo meteorológico Offline-First para el monitoreo del secado poscosecha de cacao al aire libre en **San Martín, Perú**.

> **Salvaguarda ética:** Herramienta de apoyo meteorológico orientativo. No mide la humedad interna del grano ni determina automáticamente el término del secado.

## Estructura del proyecto

- `backend/` — API REST en **Python 3.12 + FastAPI + PostgreSQL 16** (ingesta idempotente con `reading_uuid`, pronóstico Open-Meteo y motor determinista explicable).
- `frontend/` — **PWA Offline-First** en **SvelteKit + TypeScript + Tailwind CSS + Dexie (IndexedDB) + Workbox**.
- `simulator/` — Simulador CLI en Python del nodo IoT ESP32 (modos `online`, `offline-burst` y `duplicate-test`).
- `docker-compose.yml` — Orquestación de PostgreSQL 16 y backend FastAPI.

## Arranque rápido

### 1. Configurar variables de entorno

En macOS / Linux / Git Bash:

```bash
cp .env.example .env
```

En Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

### 2. Levantar PostgreSQL y Backend con Docker

```bash
docker compose up -d --build
```

Verifica que el backend responda en `http://localhost:8000/health` y la documentación interactiva en `http://localhost:8000/docs`.

### 3. Instalar y compilar la PWA (Frontend)

```bash
cd frontend
npm install
npm run build
```

Para previsualizar la PWA compilada (con Service Worker e IndexedDB offline) en `http://localhost:4173`:

```bash
npm run preview
```

### 4. Simular el nodo IoT ESP32 (opcional)

Desde la raíz del proyecto (ver detalles en `simulator/README.md`):

```bash
python simulator/simulate_node.py --mode offline-burst
python simulator/simulate_node.py --mode duplicate-test
python simulator/simulate_node.py --mode online --count 3
```

## Pruebas y verificación

- **Backend (`pytest` en Docker):**
  ```bash
  docker compose exec -T backend pytest -v
  ```
- **Frontend (`svelte-check` y `vitest`):**
  ```bash
  cd frontend
  npm run check
  npx vitest run
  ```

## Principios de arquitectura (`AGENTS.md`)

1. **Separación estricta de fuentes:** observaciones locales del nodo IoT (`sensor_readings`) y pronóstico externo Open-Meteo (`weather_forecasts`) nunca se mezclan.
2. **Trazabilidad obligatoria:** origen (`Nodo IoT Local` vs `Open-Meteo`) y marca temporal exacta (`captured_at` / `issued_at`) visibles en toda la PWA.
3. **Detección de antigüedad (`> 45 min`):** advertencia explícita en rojo si la última lectura local supera los 45 minutos.
4. **Idempotencia:** inserciones mediante `reading_uuid` con `ON CONFLICT (reading_uuid) DO NOTHING`.
5. **Reglas explicables:** clasificación determinista (`FAVORABLE`, `PRECAUCION`, `RIESGO_ALTO`) con lista textual de motivos.
6. **Salvaguarda ética permanente** visible en la API y en el pie de página de la PWA.
