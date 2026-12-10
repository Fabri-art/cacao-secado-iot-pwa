"""Motor de reglas determinista y explicable para secado poscosecha de cacao.

Prohibido utilizar cajas negras: cada clasificación devuelve siempre la lista
textual de reglas activadas y la salvaguarda ética permanente.
"""

from typing import Literal

from app.schemas import EvaluationOut

# Umbrales parametrizables para calibración futura con especialistas agrónomos
RAIN_MM_HIGH_RISK_THRESHOLD: float = 0.0
HUMIDITY_HIGH_RISK_THRESHOLD: float = 80.0
TEMP_HIGH_RISK_THRESHOLD: float = 36.0
PRECIP_PROB_CAUTION_THRESHOLD: int = 60
HUMIDITY_CAUTION_THRESHOLD: float = 65.0
TEMP_LOW_CAUTION_THRESHOLD: float = 24.0

# Mensajes explicables por regla
REASON_RAIN_OBSERVED = "Lluvia local observada en el tendal. Cubrir lote inmediatamente."
REASON_HUMIDITY_CRITICAL = "Humedad relativa crítica (> 80 %). Riesgo de rehidratación y moho."
REASON_TEMP_EXCESSIVE = "Temperatura excesiva (> 36 °C). Riesgo de arrebatamiento del grano."
REASON_FORECAST_HIGH_RAIN_PROB = "Pronóstico externo indica alta probabilidad de lluvia próxima."
REASON_SUBOPTIMAL_DRYING = "Condiciones subóptimas para secado rápido; vigilar lote."
REASON_FAVORABLE = "Condiciones ambientales favorables para secado al aire libre."
REASON_NO_LOCAL_DATA = (
    "Sin lectura local del nodo IoT disponible; no es posible confirmar condiciones favorables en el tendal."
)

ETHICAL_DISCLAIMER = (
    "Apoyo meteorológico orientativo. No mide humedad interna del grano ni determina el fin del secado."
)


def evaluate_drying_conditions(
    temperature_c: float | None,
    humidity_pct: float | None,
    rain_mm: float | None,
    precip_prob_pct: int | None,
) -> EvaluationOut:
    """Clasifica condiciones de secado en RIESGO_ALTO, PRECAUCION o FAVORABLE.

    Evalúa de forma determinista todas las reglas aplicables y selecciona la
    severidad más alta, devolviendo siempre la lista completa de motivos.
    """
    high_risk_reasons: list[str] = []
    caution_reasons: list[str] = []

    # 1. Reglas de RIESGO_ALTO (observación local crítica)
    if rain_mm is not None and rain_mm > RAIN_MM_HIGH_RISK_THRESHOLD:
        high_risk_reasons.append(REASON_RAIN_OBSERVED)

    if humidity_pct is not None and humidity_pct > HUMIDITY_HIGH_RISK_THRESHOLD:
        high_risk_reasons.append(REASON_HUMIDITY_CRITICAL)

    if temperature_c is not None and temperature_c > TEMP_HIGH_RISK_THRESHOLD:
        high_risk_reasons.append(REASON_TEMP_EXCESSIVE)

    # 2. Reglas de PRECAUCION (pronóstico externo y condiciones locales subóptimas)
    if precip_prob_pct is not None and precip_prob_pct >= PRECIP_PROB_CAUTION_THRESHOLD:
        caution_reasons.append(REASON_FORECAST_HIGH_RAIN_PROB)

    suboptimal_humidity = (
        humidity_pct is not None
        and HUMIDITY_CAUTION_THRESHOLD < humidity_pct <= HUMIDITY_HIGH_RISK_THRESHOLD
    )
    suboptimal_temp = temperature_c is not None and temperature_c < TEMP_LOW_CAUTION_THRESHOLD
    if suboptimal_humidity or suboptimal_temp:
        caution_reasons.append(REASON_SUBOPTIMAL_DRYING)

    # Salvaguarda: no reportar FAVORABLE si no existe observación local del nodo IoT
    has_local_observation = any(
        val is not None for val in (temperature_c, humidity_pct, rain_mm)
    )
    if not has_local_observation:
        caution_reasons.append(REASON_NO_LOCAL_DATA)

    level: Literal["RIESGO_ALTO", "PRECAUCION", "FAVORABLE"]
    reasons: list[str]

    if high_risk_reasons:
        level = "RIESGO_ALTO"
        reasons = high_risk_reasons + caution_reasons
    elif caution_reasons:
        level = "PRECAUCION"
        reasons = caution_reasons
    else:
        level = "FAVORABLE"
        reasons = [REASON_FAVORABLE]

    return EvaluationOut(
        level=level,
        reasons=reasons,
        disclaimer=ETHICAL_DISCLAIMER,
    )
