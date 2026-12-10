# Simulador de Nodo IoT ESP32 (Cacao Secado — San Martín, Perú)

Simula lecturas climáticas locales del tendal en Tarapoto (temperatura `25–35 °C`, humedad `55–86 %`, lluvia en múltiplos de `0.3 mm`) y la cola local en microSD (`simulator/sd_queue.jsonl`) para validar conectividad intermitente e idempotencia.

## Requisitos

Instalar `requests` (usando el entorno virtual del backend o Python 3.12+):

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r simulator\requirements.txt
```

## Comandos de ejecución

Asegúrate de tener el backend levantado (`docker compose up -d`). Puedes cambiar el destino con `--api-url http://localhost:8000`.

### 1. Modo `online` (envío cada 5 s)

Infinito (detener con `Ctrl+C`):

```powershell
.\backend\.venv\Scripts\python.exe simulator\simulate_node.py --mode online
```

Finito (ej. 3 lecturas para pruebas):

```powershell
.\backend\.venv\Scripts\python.exe simulator\simulate_node.py --mode online --count 3
```

### 2. Modo `offline-burst` (60 min offline → 6 lecturas en `sd_queue.jsonl` + ráfaga)

```powershell
.\backend\.venv\Scripts\python.exe simulator\simulate_node.py --mode offline-burst
```

### 3. Modo `duplicate-test` (reenvío exacto de `sd_queue.jsonl` para validar cero duplicados)

```powershell
.\backend\.venv\Scripts\python.exe simulator\simulate_node.py --mode duplicate-test
```

Resultado esperado: `{"inserted": 0, "duplicates_ignored": 6}`.
