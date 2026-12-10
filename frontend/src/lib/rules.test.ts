import { describe, expect, it } from 'vitest';
import {
	computeDataFreshness,
	ETHICAL_DISCLAIMER,
	evaluateDryingConditions,
	REASON_FAVORABLE,
	REASON_FORECAST_HIGH_RAIN_PROB,
	REASON_HUMIDITY_CRITICAL,
	REASON_NO_LOCAL_DATA,
	REASON_RAIN_OBSERVED,
	REASON_SUBOPTIMAL_DRYING,
	REASON_TEMP_EXCESSIVE
} from './rules';

describe('evaluateDryingConditions (motor determinista y explicable)', () => {
	it('clasifica RIESGO_ALTO cuando hay lluvia local observada (rain_mm > 0)', () => {
		const res = evaluateDryingConditions({
			temperature_c: 29.0,
			humidity_pct: 60.0,
			rain_mm: 0.3,
			precip_prob_pct: 20
		});
		expect(res.level).toBe('RIESGO_ALTO');
		expect(res.reasons).toContain(REASON_RAIN_OBSERVED);
		expect(res.disclaimer).toBe(ETHICAL_DISCLAIMER);
	});

	it('clasifica RIESGO_ALTO cuando la humedad relativa supera 80 %', () => {
		const res = evaluateDryingConditions({
			temperature_c: 30.0,
			humidity_pct: 82.5,
			rain_mm: 0.0,
			precip_prob_pct: 10
		});
		expect(res.level).toBe('RIESGO_ALTO');
		expect(res.reasons).toContain(REASON_HUMIDITY_CRITICAL);
		expect(res.reasons).not.toContain(REASON_SUBOPTIMAL_DRYING);
		expect(res.disclaimer).toBe(ETHICAL_DISCLAIMER);
	});

	it('clasifica RIESGO_ALTO cuando la temperatura supera 36 °C', () => {
		const res = evaluateDryingConditions({
			temperature_c: 36.8,
			humidity_pct: 55.0,
			rain_mm: 0.0,
			precip_prob_pct: 15
		});
		expect(res.level).toBe('RIESGO_ALTO');
		expect(res.reasons).toContain(REASON_TEMP_EXCESSIVE);
		expect(res.disclaimer).toBe(ETHICAL_DISCLAIMER);
	});

	it('devuelve todos los motivos cuando se activan múltiples reglas simultáneas', () => {
		const res = evaluateDryingConditions({
			temperature_c: 37.5,
			humidity_pct: 85.0,
			rain_mm: 0.9,
			precip_prob_pct: 75
		});
		expect(res.level).toBe('RIESGO_ALTO');
		expect(res.reasons).toContain(REASON_RAIN_OBSERVED);
		expect(res.reasons).toContain(REASON_HUMIDITY_CRITICAL);
		expect(res.reasons).toContain(REASON_TEMP_EXCESSIVE);
		expect(res.reasons).toContain(REASON_FORECAST_HIGH_RAIN_PROB);
	});

	it('clasifica PRECAUCION cuando el pronóstico externo indica probabilidad >= 60 %', () => {
		const res = evaluateDryingConditions({
			temperature_c: 31.0,
			humidity_pct: 58.0,
			rain_mm: 0.0,
			precip_prob_pct: 60
		});
		expect(res.level).toBe('PRECAUCION');
		expect(res.reasons).toEqual([REASON_FORECAST_HIGH_RAIN_PROB]);
		expect(res.disclaimer).toBe(ETHICAL_DISCLAIMER);
	});

	it('clasifica PRECAUCION cuando humedad > 65 % o temperatura < 24 °C', () => {
		const resHum = evaluateDryingConditions({
			temperature_c: 30.0,
			humidity_pct: 70.0,
			rain_mm: 0.0,
			precip_prob_pct: 10
		});
		expect(resHum.level).toBe('PRECAUCION');
		expect(resHum.reasons).toEqual([REASON_SUBOPTIMAL_DRYING]);

		const resTemp = evaluateDryingConditions({
			temperature_c: 23.0,
			humidity_pct: 55.0,
			rain_mm: 0.0,
			precip_prob_pct: 10
		});
		expect(resTemp.level).toBe('PRECAUCION');
		expect(resTemp.reasons).toEqual([REASON_SUBOPTIMAL_DRYING]);
	});

	it('nunca devuelve FAVORABLE si no existen datos locales del nodo IoT', () => {
		const res = evaluateDryingConditions({
			temperature_c: null,
			humidity_pct: null,
			rain_mm: null,
			precip_prob_pct: 10
		});
		expect(res.level).toBe('PRECAUCION');
		expect(res.reasons).toContain(REASON_NO_LOCAL_DATA);
	});

	it('clasifica FAVORABLE cuando todas las variables están en rango óptimo', () => {
		const res = evaluateDryingConditions({
			temperature_c: 31.5,
			humidity_pct: 58.0,
			rain_mm: 0.0,
			precip_prob_pct: 20
		});
		expect(res.level).toBe('FAVORABLE');
		expect(res.reasons).toEqual([REASON_FAVORABLE]);
		expect(res.disclaimer).toBe(ETHICAL_DISCLAIMER);
	});
});

describe('computeDataFreshness (control de antigüedad > 45 min)', () => {
	const baseNow = Date.parse('2026-12-04T18:00:00.000Z');

	it('marca vigente (isStale = false) una lectura de hace 12 min con texto legible', () => {
		const capturedAt = new Date(baseNow - 12 * 60_000).toISOString();
		const res = computeDataFreshness(capturedAt, baseNow, 45);
		expect(res.isStale).toBe(false);
		expect(res.ageMinutes).toBe(12);
		expect(res.humanAge).toBe('hace 12 min');
	});

	it('marca vigente justo en el límite exacto de 45 min (no supera 45 min)', () => {
		const capturedAt = new Date(baseNow - 45 * 60_000).toISOString();
		const res = computeDataFreshness(capturedAt, baseNow, 45);
		expect(res.isStale).toBe(false);
		expect(res.ageMinutes).toBe(45);
		expect(res.humanAge).toBe('hace 45 min');
	});

	it('marca dato antiguo (isStale = true) al superar los 45 minutos (46 min y 75 min)', () => {
		const at46Min = new Date(baseNow - 46 * 60_000).toISOString();
		const res46 = computeDataFreshness(at46Min, baseNow, 45);
		expect(res46.isStale).toBe(true);
		expect(res46.ageMinutes).toBe(46);
		expect(res46.humanAge).toBe('hace 46 min');

		const at75Min = new Date(baseNow - 75 * 60_000).toISOString();
		const res75 = computeDataFreshness(at75Min, baseNow, 45);
		expect(res75.isStale).toBe(true);
		expect(res75.ageMinutes).toBe(75);
		expect(res75.humanAge).toBe('hace 1 h 15 min');
	});

	it('marca dato antiguo ante fechas nulas o inválidas por seguridad', () => {
		expect(computeDataFreshness(null, baseNow).isStale).toBe(true);
		expect(computeDataFreshness('fecha-invalida', baseNow).isStale).toBe(true);
	});
});
