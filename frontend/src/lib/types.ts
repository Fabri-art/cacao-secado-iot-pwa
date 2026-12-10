export type DryingLevel = 'RIESGO_ALTO' | 'PRECAUCION' | 'FAVORABLE';

/**
 * Observación local del Nodo IoT (ESP32).
 * Estrictamente separada del pronóstico meteorológico externo.
 */
export interface ObservationRecord {
	id: number;
	source_label: 'Nodo IoT Local';
	reading_uuid: string;
	node_id: string;
	lot_code: string | null;
	temperature_c: number | null;
	humidity_pct: number | null;
	rain_mm: number;
	rain_tips: number;
	sensor_status: string;
	captured_at: string;
	received_at: string;
	sync_mode: string;
	age_minutes?: number | null;
	is_stale?: boolean | null;
}

/**
 * Pronóstico meteorológico externo (Open-Meteo).
 * Estrictamente separado de la observación del nodo IoT local.
 */
export interface ForecastRecord {
	id: number;
	source_name: string;
	location_name: string;
	precip_prob_pct: number | null;
	precip_expected_mm: number | null;
	forecast_category: string | null;
	issued_at: string;
	valid_until: string;
	fetched_at: string;
}

export interface DryingEvaluation {
	level: DryingLevel;
	reasons: string[];
	disclaimer: string;
}

export interface DashboardPayload {
	observation: ObservationRecord | null;
	forecast: ForecastRecord | null;
	evaluation: DryingEvaluation;
	history: ObservationRecord[];
}

export interface CachedDashboardRecord {
	id: string;
	payload: DashboardPayload;
	savedAt: string;
}

export interface DataFreshness {
	ageMinutes: number | null;
	isStale: boolean;
	humanAge: string;
}
