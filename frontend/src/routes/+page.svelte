<script lang="ts">
	import { onMount } from 'svelte';
	import CircleCheck from 'lucide-svelte/icons/circle-check';
	import CloudRain from 'lucide-svelte/icons/cloud-rain';
	import Radio from 'lucide-svelte/icons/radio';
	import RefreshCw from 'lucide-svelte/icons/refresh-cw';
	import ShieldAlert from 'lucide-svelte/icons/shield-alert';
	import ShieldCheck from 'lucide-svelte/icons/shield-check';
	import TriangleAlert from 'lucide-svelte/icons/triangle-alert';
	import WifiOff from 'lucide-svelte/icons/wifi-off';
	import { Alert, AlertDescription, AlertTitle } from '$lib/components/ui/alert';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Card, CardContent } from '$lib/components/ui/card';
	import {
		loadDashboardSnapshot,
		loadLocalReadingsHistory,
		saveDashboardSnapshot
	} from '$lib/db';
	import {
		ETHICAL_FOOTER_TEXT,
		formatDateTime,
		formatForecastCategory,
		formatNumber,
		formatShortTime,
		levelLabel,
		STALE_WARNING_TEXT
	} from '$lib/formatters';
	import {
		computeDataFreshness,
		evaluateDryingConditions,
		STALE_THRESHOLD_MINUTES
	} from '$lib/rules';
	import type {
		DashboardPayload,
		DryingEvaluation,
		ForecastRecord,
		ObservationRecord
	} from '$lib/types';

	const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(
		/\/+$/,
		''
	);
	const FETCH_TIMEOUT_MS = 4000;

	let observation = $state<ObservationRecord | null>(null);
	let forecast = $state<ForecastRecord | null>(null);
	let history = $state<ObservationRecord[]>([]);
	let savedAt = $state<string | null>(null);
	let isOnline = $state<boolean>(typeof navigator !== 'undefined' ? navigator.onLine : true);
	let usingCachedFallback = $state<boolean>(false);
	let isLoading = $state<boolean>(true);
	let isRefreshingForecast = $state<boolean>(false);
	let statusNotice = $state<string | null>(null);
	let nowMs = $state<number>(Date.now());

	let freshness = $derived(
		computeDataFreshness(observation?.captured_at, nowMs, STALE_THRESHOLD_MINUTES)
	);

	// Evaluación determinista local sincronizada con el motor del backend
	let evaluation = $derived<DryingEvaluation>(
		evaluateDryingConditions({
			temperature_c: observation?.temperature_c ?? null,
			humidity_pct: observation?.humidity_pct ?? null,
			rain_mm: observation?.rain_mm ?? null,
			precip_prob_pct: forecast?.precip_prob_pct ?? null
		})
	);

	let bannerState = $derived<'stale' | 'offline_fresh' | 'online_fresh' | 'empty'>(
		!observation
			? 'empty'
			: freshness.isStale
				? 'stale'
				: !isOnline || usingCachedFallback
					? 'offline_fresh'
					: 'online_fresh'
	);

	let recentHistoryDesc = $derived([...history].reverse().slice(0, 12));

	let isConnectedLive = $derived(isOnline && !usingCachedFallback);

	// Único punto focal con color semántico (emerald / amber / rose)
	let heroAccent = $derived(
		evaluation.level === 'RIESGO_ALTO'
			? {
					card: 'border-rose-200',
					iconWrap: 'bg-rose-600 text-white',
					badge: 'bg-rose-50 text-rose-700 border-rose-200',
					title: 'text-rose-950',
					badgeText: 'Riesgo alto'
				}
			: evaluation.level === 'PRECAUCION'
				? {
						card: 'border-amber-200',
						iconWrap: 'bg-amber-500 text-white',
						badge: 'bg-amber-50 text-amber-800 border-amber-200',
						title: 'text-amber-950',
						badgeText: 'Precaución'
					}
				: {
						card: 'border-emerald-200',
						iconWrap: 'bg-emerald-600 text-white',
						badge: 'bg-emerald-50 text-emerald-700 border-emerald-200',
						title: 'text-emerald-950',
						badgeText: 'Favorable'
					}
	);

	async function fetchWithTimeout(url: string, init: RequestInit = {}): Promise<Response> {
		const controller = new AbortController();
		const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
		try {
			return await fetch(url, {
				...init,
				signal: controller.signal
			});
		} finally {
			clearTimeout(timer);
		}
	}

	async function restoreFromIndexedDb(): Promise<void> {
		try {
			const cached = await loadDashboardSnapshot();
			if (cached) {
				observation = cached.payload.observation;
				forecast = cached.payload.forecast;
				history = cached.payload.history;
				savedAt = cached.savedAt;
			} else {
				const localHistory = await loadLocalReadingsHistory(24);
				history = localHistory;
				observation = localHistory.length > 0 ? localHistory[localHistory.length - 1] : null;
				forecast = null;
			}
		} catch (err) {
			console.warn('[OfflineDB] No se pudo leer IndexedDB:', err);
		}
	}

	async function loadDashboard(): Promise<void> {
		isLoading = true;
		statusNotice = null;
		nowMs = Date.now();

		const currentlyOnline = typeof navigator !== 'undefined' ? navigator.onLine : true;
		isOnline = currentlyOnline;

		if (!currentlyOnline) {
			usingCachedFallback = true;
			await restoreFromIndexedDb();
			isLoading = false;
			return;
		}

		try {
			const response = await fetchWithTimeout(`${API_BASE_URL}/api/v1/dashboard`, {
				headers: { Accept: 'application/json' }
			});
			if (!response.ok) {
				throw new Error(`HTTP ${response.status}`);
			}

			const payload = (await response.json()) as DashboardPayload;
			const savedTimestamp = new Date().toISOString();

			observation = payload.observation;
			forecast = payload.forecast;
			history = payload.history;
			savedAt = savedTimestamp;
			usingCachedFallback = false;

			await saveDashboardSnapshot(payload, savedTimestamp);
		} catch {
			// Fallback silencioso y seguro a IndexedDB (sin pantalla de error rota)
			usingCachedFallback = true;
			await restoreFromIndexedDb();
			statusNotice =
				'No se pudo contactar al servidor en 4 s; mostrando la última copia guardada en este dispositivo.';
		} finally {
			nowMs = Date.now();
			isLoading = false;
		}
	}

	async function handleRefreshForecast(): Promise<void> {
		if (!isOnline) {
			statusNotice = 'Sin conexión: no es posible consultar Open-Meteo ahora.';
			return;
		}
		isRefreshingForecast = true;
		statusNotice = null;
		try {
			const resp = await fetchWithTimeout(`${API_BASE_URL}/api/v1/forecast/refresh`, {
				method: 'POST',
				headers: { Accept: 'application/json' }
			});
			if (!resp.ok) {
				throw new Error(`HTTP ${resp.status}`);
			}
			await loadDashboard();
		} catch {
			statusNotice =
				'No se pudo actualizar el pronóstico de Open-Meteo. Se conservan los datos locales guardados.';
		} finally {
			isRefreshingForecast = false;
		}
	}

	onMount(() => {
		const handleOnline = () => {
			isOnline = true;
			void loadDashboard();
		};
		const handleOffline = () => {
			isOnline = false;
			usingCachedFallback = true;
			nowMs = Date.now();
		};

		window.addEventListener('online', handleOnline);
		window.addEventListener('offline', handleOffline);

		// Actualiza reloj cada 30 s para disparar alerta de dato antiguo (> 45 min) en vivo
		const clockTimer = setInterval(() => {
			nowMs = Date.now();
		}, 30_000);

		void loadDashboard();

		return () => {
			window.removeEventListener('online', handleOnline);
			window.removeEventListener('offline', handleOffline);
			clearInterval(clockTimer);
		};
	});
</script>

<div class="min-h-screen flex flex-col bg-slate-50 text-slate-900">
	<!-- Header limpio y compacto sobre blanco -->
	<header class="bg-white border-b border-slate-200 px-4 sm:px-6 py-3.5">
		<div class="max-w-4xl mx-auto flex items-center justify-between gap-3">
			<div class="min-w-0">
				<h1 class="text-base sm:text-lg font-semibold tracking-tight text-slate-900 truncate">
					CacaoSecado San Martín
				</h1>
				<p class="text-xs text-slate-500 truncate">Tarapoto · Monitoreo de secado</p>
			</div>

			<Badge
				variant="outline"
				class="shrink-0 gap-1.5 font-medium {isConnectedLive
					? 'border-emerald-200 bg-emerald-50/70 text-emerald-800'
					: 'border-amber-200 bg-amber-50/80 text-amber-800'}"
			>
				<span
					class="size-2 rounded-full {isConnectedLive ? 'bg-emerald-500' : 'bg-amber-500'}"
					aria-hidden="true"
				></span>
				{isConnectedLive ? 'En línea' : 'Sin conexión'}
			</Badge>
		</div>
	</header>

	<main class="flex-1 px-4 sm:px-6 py-5">
		<div class="max-w-4xl mx-auto space-y-5">
			<!-- Estado de vigencia y conectividad -->
			<section aria-live="polite" class="space-y-2">
				{#if bannerState === 'stale'}
					<Alert variant="destructive" class="border-rose-200 bg-rose-50 text-rose-900">
						<TriangleAlert class="size-4 shrink-0 mt-0.5 text-rose-600" />
						<div class="space-y-0.5">
							<AlertTitle class="text-rose-950 font-semibold">
								{STALE_WARNING_TEXT}
							</AlertTitle>
							<AlertDescription class="text-xs text-rose-800">
								Última captura local: {freshness.humanAge} (supera los {STALE_THRESHOLD_MINUTES}
								min).
								{#if !isConnectedLive}
									Sin conexión activa.
								{/if}
							</AlertDescription>
						</div>
					</Alert>
				{:else if bannerState === 'offline_fresh'}
					<Alert variant="warning" class="border-amber-200 bg-amber-50 text-amber-950">
						<WifiOff class="size-4 shrink-0 mt-0.5 text-amber-700" />
						<div class="space-y-0.5">
							<AlertTitle class="font-semibold text-amber-950">
								Sin conexión · Última lectura guardada vigente ({freshness.humanAge})
							</AlertTitle>
							<AlertDescription class="text-xs text-amber-800">
								Respaldo en IndexedDB: {formatDateTime(savedAt)}
							</AlertDescription>
						</div>
					</Alert>
				{:else if bannerState === 'online_fresh'}
					<div class="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-slate-500">
						<span class="inline-flex items-center gap-1.5 font-medium text-emerald-700">
							<CircleCheck class="size-3.5" />
							Dato local vigente ({freshness.humanAge})
						</span>
						<span class="tabular-nums">Actualizado: {formatDateTime(savedAt)}</span>
					</div>
				{:else}
					<div class="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
						{isLoading
							? 'Cargando información del tendal...'
							: 'Aún no hay lecturas guardadas en el dispositivo ni en el servidor.'}
					</div>
				{/if}

				{#if statusNotice}
					<p class="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-600">
						{statusNotice}
					</p>
				{/if}
			</section>

			<!-- Semáforo Protagonista (único punto focal con color semántico fuerte) -->
			<Card class="rounded-2xl border bg-white shadow-none {heroAccent.card}">
				<CardContent class="p-5 sm:p-6 space-y-5">
					<div class="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
						<div class="flex items-start gap-3.5">
							<div
								class="size-12 sm:size-14 rounded-2xl flex items-center justify-center shrink-0 {heroAccent.iconWrap}"
							>
								{#if evaluation.level === 'RIESGO_ALTO'}
									<ShieldAlert class="size-6 sm:size-7" />
								{:else if evaluation.level === 'PRECAUCION'}
									<TriangleAlert class="size-6 sm:size-7" />
								{:else}
									<ShieldCheck class="size-6 sm:size-7" />
								{/if}
							</div>

							<div class="space-y-1.5">
								<div class="flex flex-wrap items-center gap-2">
									<h2 class="text-2xl sm:text-3xl font-bold tracking-tight {heroAccent.title}">
										{levelLabel(evaluation.level)}
									</h2>
									<Badge variant="outline" class="font-medium {heroAccent.badge}">
										{heroAccent.badgeText}
									</Badge>
								</div>

								<ul class="space-y-1 text-sm text-slate-700 leading-relaxed">
									{#each evaluation.reasons as reason}
										<li class="flex items-start gap-2">
											<span class="mt-2 size-1.5 rounded-full bg-slate-400 shrink-0"></span>
											<span>{reason}</span>
										</li>
									{/each}
								</ul>
							</div>
						</div>
					</div>

					<!-- Botones sobrios con altura cómoda (min-h-11) -->
					<div class="flex flex-col sm:flex-row gap-2.5 pt-1">
						<Button
							variant="default"
							class="min-h-11 sm:px-5 bg-slate-900 hover:bg-slate-800 text-white"
							onclick={() => void loadDashboard()}
							disabled={isLoading}
						>
							<RefreshCw class="size-4 {isLoading ? 'animate-spin' : ''}" />
							{isLoading ? 'Actualizando...' : 'Actualizar ahora'}
						</Button>
						<Button
							variant="outline"
							class="min-h-11 sm:px-5 border-slate-200 bg-white text-slate-800 hover:bg-slate-50"
							onclick={() => void handleRefreshForecast()}
							disabled={isRefreshingForecast || !isOnline}
						>
							<CloudRain class="size-4 text-slate-600" />
							{isRefreshingForecast ? 'Consultando Open-Meteo...' : 'Refrescar pronóstico'}
						</Button>
					</div>
				</CardContent>
			</Card>

			<!-- Dos tarjetas limpias estrictamente separadas: Observación Local vs Pronóstico Externo -->
			<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<!-- 1. Observación Local del Tendal -->
				<Card
					aria-labelledby="card-local-title"
					class="rounded-2xl border border-slate-200 bg-white shadow-none"
				>
					<CardContent class="p-5 space-y-5">
						<div class="flex items-center justify-between gap-2">
							<div class="flex items-center gap-2 min-w-0">
								<Radio class="size-4 text-emerald-600 shrink-0" />
								<h2 id="card-local-title" class="text-sm font-semibold text-slate-900 truncate">
									1. Observación Local del Tendal
								</h2>
							</div>
							<Badge
								variant="outline"
								class="border-emerald-200 bg-emerald-50/70 text-emerald-700 font-medium"
							>
								Nodo IoT Local
							</Badge>
						</div>

						{#if observation}
							{#if freshness.isStale}
								<p
									class="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800"
								>
									Dato antiguo ({freshness.humanAge}): supera los {STALE_THRESHOLD_MINUTES} min.
								</p>
							{/if}

							<div class="grid grid-cols-3 divide-x divide-slate-100">
								<div class="pr-3">
									<p class="text-xs text-slate-500">Temperatura</p>
									<p class="mt-1 text-2xl sm:text-3xl font-semibold tabular-nums text-slate-900">
										{formatNumber(observation.temperature_c, 1)}<span
											class="text-sm font-normal text-slate-500"
										>
											°C</span
										>
									</p>
								</div>

								<div class="px-3">
									<p class="text-xs text-slate-500">Humedad</p>
									<p class="mt-1 text-2xl sm:text-3xl font-semibold tabular-nums text-slate-900">
										{formatNumber(observation.humidity_pct, 1)}<span
											class="text-sm font-normal text-slate-500"
										>
											%</span
										>
									</p>
								</div>

								<div class="pl-3">
									<p class="text-xs text-slate-500">Lluvia</p>
									<p class="mt-1 text-2xl sm:text-3xl font-semibold tabular-nums text-slate-900">
										{formatNumber(observation.rain_mm, 1)}<span
											class="text-sm font-normal text-slate-500"
										>
											mm</span
										>
									</p>
									<p class="mt-0.5 text-[11px] text-slate-400 tabular-nums">
										{observation.rain_tips} tips
									</p>
								</div>
							</div>

							<div class="border-t border-slate-100 pt-3.5 text-xs text-slate-500 space-y-1">
								<p>
									<span class="font-medium text-slate-700">Origen:</span> Nodo IoT Local ·
									{observation.node_id}
									{#if observation.lot_code}
										· {observation.lot_code}
									{/if}
								</p>
								<p class="tabular-nums">
									<span class="font-medium text-slate-700">Capturado:</span>
									{formatDateTime(observation.captured_at)} ({freshness.humanAge}) ·
									{observation.sync_mode}
								</p>
							</div>
						{:else}
							<p class="text-sm text-slate-500 py-2">
								Sin lectura local del Nodo IoT disponible todavía.
							</p>
						{/if}
					</CardContent>
				</Card>

				<!-- 2. Pronóstico Externo (2 h) -->
				<Card
					aria-labelledby="card-forecast-title"
					class="rounded-2xl border border-slate-200 bg-white shadow-none"
				>
					<CardContent class="p-5 space-y-5">
						<div class="flex items-center justify-between gap-2">
							<div class="flex items-center gap-2 min-w-0">
								<CloudRain class="size-4 text-sky-600 shrink-0" />
								<h2 id="card-forecast-title" class="text-sm font-semibold text-slate-900 truncate">
									2. Pronóstico Externo (2 h)
								</h2>
							</div>
							<Badge
								variant="outline"
								class="border-sky-200 bg-sky-50/70 text-sky-700 font-medium"
							>
								Open-Meteo
							</Badge>
						</div>

						{#if forecast}
							<div class="grid grid-cols-3 divide-x divide-slate-100">
								<div class="pr-3">
									<p class="text-xs text-slate-500">Prob. lluvia</p>
									<p class="mt-1 text-2xl sm:text-3xl font-semibold tabular-nums text-slate-900">
										{forecast.precip_prob_pct ?? '—'}<span
											class="text-sm font-normal text-slate-500"
										>
											%</span
										>
									</p>
								</div>

								<div class="px-3">
									<p class="text-xs text-slate-500">Prevista</p>
									<p class="mt-1 text-2xl sm:text-3xl font-semibold tabular-nums text-slate-900">
										{formatNumber(forecast.precip_expected_mm, 1)}<span
											class="text-sm font-normal text-slate-500"
										>
											mm</span
										>
									</p>
								</div>

								<div class="pl-3">
									<p class="text-xs text-slate-500">Condición</p>
									<p class="mt-2 text-sm font-semibold text-slate-900 leading-snug">
										{formatForecastCategory(forecast.forecast_category)}
									</p>
								</div>
							</div>

							<div class="border-t border-slate-100 pt-3.5 text-xs text-slate-500 space-y-1">
								<p>
									<span class="font-medium text-slate-700">Origen:</span>
									{forecast.source_name} ({forecast.location_name || 'Tarapoto, San Martín'})
								</p>
								<p class="tabular-nums">
									<span class="font-medium text-slate-700">Emitido:</span>
									{formatDateTime(forecast.issued_at)} ·
									<span class="font-medium text-slate-700">Vigencia:</span>
									{formatDateTime(forecast.valid_until)}
								</p>
							</div>
						{:else}
							<p class="text-sm text-slate-500 py-2">
								{#if !isConnectedLive}
									Pronóstico no disponible sin conexión
								{:else}
									Sin pronóstico externo vigente. Usa «Refrescar pronóstico» para consultar
									Open-Meteo.
								{/if}
							</p>
						{/if}
					</CardContent>
				</Card>
			</div>

			<!-- Historial Reciente en grilla limpia de 2 columnas -->
			<Card class="rounded-2xl border border-slate-200 bg-white shadow-none">
				<CardContent class="p-5 space-y-4">
					<div class="flex items-center justify-between gap-2">
						<div>
							<h2 class="text-sm font-semibold text-slate-900">Historial reciente</h2>
							<p class="text-xs text-slate-500">Lecturas del Nodo IoT Local</p>
						</div>
						<span class="text-xs font-medium text-slate-500 tabular-nums">
							{recentHistoryDesc.length} registros
						</span>
					</div>

					{#if recentHistoryDesc.length > 0}
						<div class="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
							{#each recentHistoryDesc as item (item.reading_uuid)}
								{@const itemFresh = computeDataFreshness(
									item.captured_at,
									nowMs,
									STALE_THRESHOLD_MINUTES
								)}
								{@const isOnlineSync = item.sync_mode === 'ONLINE'}
								<div
									class="rounded-xl border border-slate-200/80 bg-slate-50/60 p-3 flex flex-col justify-between gap-2 min-w-0"
								>
									<div class="flex items-center justify-between gap-1">
										<span class="text-[11px] font-medium text-slate-500 tabular-nums truncate">
											{formatShortTime(item.captured_at)}
										</span>
										<Badge
											variant="outline"
											class="px-1.5 py-0 text-[10px] font-medium {isOnlineSync
												? 'border-emerald-200 bg-white text-emerald-700'
												: 'border-slate-200 bg-white text-slate-600'}"
										>
											{isOnlineSync ? 'Online' : 'Offline'}
										</Badge>
									</div>

									<p class="text-sm font-semibold text-slate-900 tabular-nums">
										{formatNumber(item.temperature_c, 1)} °C · {formatNumber(item.humidity_pct, 1)} %
									</p>

									<div class="flex items-center justify-between gap-1 text-[11px] text-slate-500 tabular-nums">
										<span>Lluvia: {formatNumber(item.rain_mm, 1)} mm</span>
										{#if itemFresh.isStale}
											<span class="font-medium text-rose-600">Antiguo</span>
										{/if}
									</div>
								</div>
							{/each}
						</div>
					{:else}
						<p class="text-sm text-slate-500">
							Sin historial local registrado en este dispositivo todavía.
						</p>
					{/if}
				</CardContent>
			</Card>
		</div>
	</main>

	<!-- Aviso ético permanente y discreto -->
	<footer class="mt-4 border-t border-slate-200 bg-slate-50 px-4 sm:px-6 py-4">
		<div class="max-w-4xl mx-auto">
			<p class="text-xs text-slate-500 leading-relaxed">
				{ETHICAL_FOOTER_TEXT}
			</p>
		</div>
	</footer>
</div>
