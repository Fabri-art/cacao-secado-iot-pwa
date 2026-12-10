import type { DataFreshness, DryingEvaluation, DryingLevel } from './types';

// Umbrales parametrizables (idénticos al motor determinista del backend)
export const RAIN_MM_HIGH_RISK_THRESHOLD = 0.0;
export const HUMIDITY_HIGH_RISK_THRESHOLD = 80.0;
export const TEMP_HIGH_RISK_THRESHOLD = 36.0;
export const PRECIP_PROB_CAUTION_THRESHOLD = 60;
export const HUMIDITY_CAUTION_THRESHOLD = 65.0;
export const TEMP_LOW_CAUTION_THRESHOLD = 24.0;
export const STALE_THRESHOLD_MINUTES = 45;

// Mensajes explicables por regla
export const REASON_RAIN_OBSERVED =
	'Lluvia local observada en el tendal. Cubrir lote inmediatamente.';
export const REASON_HUMIDITY_CRITICAL =
	'Humedad relativa crítica (> 80 %). Riesgo de rehidratación y moho.';
export const REASON_TEMP_EXCESSIVE =
	'Temperatura excesiva (> 36 °C). Riesgo de arrebatamiento del grano.';
export const REASON_FORECAST_HIGH_RAIN_PROB =
	'Pronóstico externo indica alta probabilidad de lluvia próxima.';
export const REASON_SUBOPTIMAL_DRYING =
	'Condiciones subóptimas para secado rápido; vigilar lote.';
export const REASON_FAVORABLE =
	'Condiciones ambientales favorables para secado al aire libre.';
export const REASON_NO_LOCAL_DATA =
	'Sin lectura local del nodo IoT disponible; no es posible confirmar condiciones favorables en el tendal.';

export const ETHICAL_DISCLAIMER =
	'Apoyo meteorológico orientativo. No mide humedad interna del grano ni determina el fin del secado.';

export interface DryingRuleInputs {
	temperature_c: number | null;
	humidity_pct: number | null;
	rain_mm: number | null;
	precip_prob_pct: number | null;
}

/**
 * Motor de reglas determinista y explicable (réplica exacta de backend/app/rules.py).
 */
export function evaluateDryingConditions(inputs: DryingRuleInputs): DryingEvaluation {
	const { temperature_c, humidity_pct, rain_mm, precip_prob_pct } = inputs;
	const highRiskReasons: string[] = [];
	const cautionReasons: string[] = [];

	// 1. Reglas de RIESGO_ALTO
	if (rain_mm !== null && rain_mm > RAIN_MM_HIGH_RISK_THRESHOLD) {
		highRiskReasons.push(REASON_RAIN_OBSERVED);
	}

	if (humidity_pct !== null && humidity_pct > HUMIDITY_HIGH_RISK_THRESHOLD) {
		highRiskReasons.push(REASON_HUMIDITY_CRITICAL);
	}

	if (temperature_c !== null && temperature_c > TEMP_HIGH_RISK_THRESHOLD) {
		highRiskReasons.push(REASON_TEMP_EXCESSIVE);
	}

	// 2. Reglas de PRECAUCION
	if (precip_prob_pct !== null && precip_prob_pct >= PRECIP_PROB_CAUTION_THRESHOLD) {
		cautionReasons.push(REASON_FORECAST_HIGH_RAIN_PROB);
	}

	const suboptimalHumidity =
		humidity_pct !== null &&
		humidity_pct > HUMIDITY_CAUTION_THRESHOLD &&
		humidity_pct <= HUMIDITY_HIGH_RISK_THRESHOLD;
	const suboptimalTemp = temperature_c !== null && temperature_c < TEMP_LOW_CAUTION_THRESHOLD;

	if (suboptimalHumidity || suboptimalTemp) {
		cautionReasons.push(REASON_SUBOPTIMAL_DRYING);
	}

	// Salvaguarda: nunca devolver FAVORABLE si no existe observación local del nodo IoT
	const hasLocalObservation =
		temperature_c !== null || humidity_pct !== null || rain_mm !== null;
	if (!hasLocalObservation) {
		cautionReasons.push(REASON_NO_LOCAL_DATA);
	}

	let level: DryingLevel;
	let reasons: string[];

	if (highRiskReasons.length > 0) {
		level = 'RIESGO_ALTO';
		reasons = [...highRiskReasons, ...cautionReasons];
	} else if (cautionReasons.length > 0) {
		level = 'PRECAUCION';
		reasons = cautionReasons;
	} else {
		level = 'FAVORABLE';
		reasons = [REASON_FAVORABLE];
	}

	return {
		level,
		reasons,
		disclaimer: ETHICAL_DISCLAIMER
	};
}

export function formatAgeInSpanish(ageMinutes: number): string {
	const wholeMinutes = Math.floor(Math.max(0, ageMinutes));
	if (wholeMinutes < 1) {
		return 'hace menos de 1 min';
	}
	if (wholeMinutes < 60) {
		return `hace ${wholeMinutes} min`;
	}
	const hours = Math.floor(wholeMinutes / 60);
	const remainingMinutes = wholeMinutes % 60;
	if (remainingMinutes === 0) {
		return `hace ${hours} h`;
	}
	return `hace ${hours} h ${remainingMinutes} min`;
}

/**
 * Control de antigüedad (Stale Data).
 * Si Date.now() - captured_at > 45 minutos, devuelve isStale: true.
 */
export function computeDataFreshness(
	capturedAtIso: string | null | undefined,
	nowMs: number = Date.now(),
	thresholdMinutes: number = STALE_THRESHOLD_MINUTES
): DataFreshness {
	if (!capturedAtIso) {
		return {
			ageMinutes: null,
			isStale: true,
			humanAge: 'sin fecha de captura'
		};
	}

	const capturedMs = Date.parse(capturedAtIso);
	if (Number.isNaN(capturedMs)) {
		return {
			ageMinutes: null,
			isStale: true,
			humanAge: 'fecha inválida'
		};
	}

	const diffMs = Math.max(0, nowMs - capturedMs);
	const ageMinutes = Math.round((diffMs / 60_000) * 100) / 100;
	const isStale = diffMs > thresholdMinutes * 60_000;

	return {
		ageMinutes,
		isStale,
		humanAge: formatAgeInSpanish(ageMinutes)
	};
}
