import type { DryingLevel } from '$lib/types';

export const ETHICAL_FOOTER_TEXT =
	'Herramienta de apoyo meteorológico orientativo. No mide la humedad interna del grano ni determina automáticamente el término del secado.';

export const STALE_WARNING_TEXT =
	'Mostrando última lectura guardada — Dato antiguo, puede no reflejar el clima actual';

const dateTimeFormatter = new Intl.DateTimeFormat('es-PE', {
	dateStyle: 'short',
	timeStyle: 'medium'
});

const shortTimeFormatter = new Intl.DateTimeFormat('es-PE', {
	day: '2-digit',
	month: '2-digit',
	hour: '2-digit',
	minute: '2-digit'
});

export function formatDateTime(iso: string | null | undefined): string {
	if (!iso) return '—';
	const parsed = new Date(iso);
	if (Number.isNaN(parsed.getTime())) return '—';
	return dateTimeFormatter.format(parsed);
}

export function formatShortTime(iso: string | null | undefined): string {
	if (!iso) return '—';
	const parsed = new Date(iso);
	if (Number.isNaN(parsed.getTime())) return '—';
	return shortTimeFormatter.format(parsed);
}

export function formatNumber(value: number | null | undefined, digits = 1): string {
	if (value === null || value === undefined || Number.isNaN(value)) return '—';
	return value.toFixed(digits);
}

export function formatForecastCategory(category: string | null | undefined): string {
	if (!category) return 'Sin categoría';
	const normalized = category.replaceAll('_', ' ').toLowerCase();
	return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

export function levelLabel(level: DryingLevel): string {
	if (level === 'RIESGO_ALTO') return 'RIESGO ALTO';
	if (level === 'PRECAUCION') return 'PRECAUCIÓN';
	return 'FAVORABLE';
}
