# Reglas Obligatorias de Auto-Auditoría — Proyecto Cacao Secado PWA (UPeU)

Antes de dar por finalizada cualquier tarea o bloque, debes ejecutar una auto-auditoría verificando estos 6 puntos:

1. **Separación de fuentes (Prohibido mezclar):** La observación local del nodo IoT (temperatura, humedad, lluvia observada) y el pronóstico externo (Open-Meteo) deben mantenerse en tablas, esquemas JSON y tarjetas visuales estrictamente separadas.
2. **Trazabilidad obligatoria:** Todo dato mostrado en la PWA debe incluir su origen (`Nodo IoT Local` vs `Open-Meteo`) y su marca temporal exacta (`captured_at` / `issued_at`).
3. **Detección de antigüedad (Stale Data):** Si `Date.now() - captured_at > 45 minutos`, la UI debe mostrar una advertencia explícita de dato antiguo. Nunca presentar datos viejos como si fueran actuales.
4. **Idempotencia (Cero duplicados):** Toda inserción desde el nodo IoT debe validar `reading_uuid` con `ON CONFLICT DO NOTHING`.
5. **Reglas explicables (Sin caja negra):** El motor de clasificación (`FAVORABLE`, `PRECAUCION`, `RIESGO_ALTO`) debe ser determinista y devolver siempre la lista textual de motivos.
6. **Salvaguarda ética permanente:** La PWA debe mostrar siempre el aviso de que no mide la humedad interna del grano ni decide el fin del secado.

## Protocolo de Verificación Antes de Responder
- Ejecuta el linter/typecheck (`npm run check` en frontend, `pytest` en backend) después de cada cambio.
- Si encuentras un fallo o requisito incumplido, corrígelo tú mismo antes de entregar el resumen final.
- Cierra cada respuesta con una **Tabla de Auto-Auditoría (Cumple / No cumple + Evidencia)** evaluando los 6 puntos anteriores.