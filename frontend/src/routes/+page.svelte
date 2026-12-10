<script lang="ts">
	import { onMount } from 'svelte';
	import {
		AlertTriangle,
		CheckCircle2,
		Clock,
		CloudRain,
		Droplets,
		Leaf,
		Radio,
		RefreshCw,
		ShieldAlert,
		ShieldCheck,
		Sun,
		Thermometer,
		Wifi,
		WifiOff
	} from 'lucide-svelte';
	import { Alert, AlertDescription, AlertTitle } from '$lib/components/ui/alert';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import { Card, CardContent, CardHeader, CardTitle } from '$lib/components/ui/card';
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

	let heroClasses = $derived(
		evaluation.level === 'RIESGO_ALTO'
			? 'border-[#9a2a1e] bg-red-50 text-red-950'
			: evaluation.level === 'PRECAUCION'
				? 'border-amber-600 bg-amber-50 text-amber-950'
				: 'border-emerald-700 bg-emerald-50 text-emerald-950'
	);

	let heroIconBox = $derived(
		evaluation.level === 'RIESGO_ALTO'
			? 'bg-[#b91c1c] text-white'
			: evaluation.level === 'PRECAUCION'
				? 'bg-amber-500 text-stone-950'
				: 'bg-emerald-700 text-white'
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
				'No se pudo contactar al servidor en 4 s; mostrando última copia guardada en este dispositivo.';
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

<!-- Diseño principal: Estructura Bento Agro (Opción A) + Identidad Tierra & Cacao (Opción C) -->
<div class="min-h-screen flex flex-col bg-[#f7f2ea] text-stone-950">
	<!-- Cabecera institucional en cacao oscuro de alto contraste -->
	<header class="bg-[#3d2314] text-[#fdf8f0] border-b-4 border-amber-500 px-3 sm:px-6 py-3.5 shadow-sm">
		<div class="max-w-5xl mx-auto flex items-center justify-between gap-2.5">
			<div class="flex items-center gap-2.5 min-w-0">
				<div
					class="size-10 rounded-xl bg-amber-500 text-[#3d2314] flex items-center justify-center shrink-0 shadow-xs"
				>
					<Sun class="size-6" />
				</div>
				<div class="min-w-0">
					<p class="text-[11px] font-bold uppercase tracking-wider text-amber-300 truncate">
						San Martín, Perú · Secado de Cacao
					</p>
					<h1 class="text-lg sm:text-xl font-black tracking-tight leading-tight truncate">
						CacaoSecado San Martín
					</h1>
				</div>
			</div>

			<Badge
				variant={isOnline && !usingCachedFallback ? 'success' : 'warning'}
				class="shrink-0 px-2.5 sm:px-3 py-1 font-extrabold uppercase tracking-wide border-2 {isOnline &&
				!usingCachedFallback
					? 'bg-emerald-400 text-stone-950 border-white'
					: 'bg-amber-300 text-stone-950 border-white'}"
			>
				{#if isOnline && !usingCachedFallback}
					<Wifi class="size-3.5" />
					En línea
				{:else}
					<WifiOff class="size-3.5" />
					Sin conexión
				{/if}
			</Badge>
		</div>
	</header>

	<main class="flex-1 px-3 sm:px-6 py-4">
		<div class="max-w-5xl mx-auto space-y-4">
			<!-- Banner superior de estado (3 estados claros: Verde / Ámbar / Rojo > 45 min) -->
			<section aria-live="polite" class="space-y-2">
				{#if bannerState === 'stale'}
					<Alert variant="destructive" class="border-2 border-[#7f1d1d] bg-[#b91c1c] text-white shadow-sm">
						<AlertTriangle class="size-5 shrink-0 mt-0.5 text-amber-200" />
						<div class="space-y-1">
							<AlertTitle class="text-white font-extrabold">
								{STALE_WARNING_TEXT}
							</AlertTitle>
							<AlertDescription class="text-red-100 text-xs sm:text-sm font-semibold">
								Antigüedad de lectura local: {freshness.humanAge} (supera los {STALE_THRESHOLD_MINUTES}
								min).
								{#if !isOnline || usingCachedFallback}
									Modo sin conexión activo.
								{/if}
							</AlertDescription>
						</div>
					</Alert>
				{:else if bannerState === 'offline_fresh'}
					<Alert variant="warning" class="border-2 border-amber-800 bg-amber-200 text-stone-950 shadow-xs">
						<WifiOff class="size-5 shrink-0 mt-0.5 text-amber-900" />
						<div>
							<AlertTitle class="font-extrabold">
								Sin conexión — Mostrando última lectura guardada vigente ({freshness.humanAge})
							</AlertTitle>
							<AlertDescription class="text-stone-900 text-xs font-semibold">
								Copia local en IndexedDB: {formatDateTime(savedAt)}.
							</AlertDescription>
						</div>
					</Alert>
				{:else if bannerState === 'online_fresh'}
					<Alert variant="success" class="border-2 border-emerald-800 bg-emerald-100 text-emerald-950 shadow-xs">
						<CheckCircle2 class="size-5 shrink-0 mt-0.5 text-emerald-800" />
						<div>
							<AlertTitle class="font-extrabold">
								En línea — Dato local vigente ({freshness.humanAge})
							</AlertTitle>
							<AlertDescription class="text-emerald-900 text-xs font-semibold">
								Sincronizado y respaldado localmente: {formatDateTime(savedAt)}.
							</AlertDescription>
						</div>
					</Alert>
				{:else}
					<Alert class="border-2 border-stone-300 bg-[#fffdf9] text-stone-950">
						<Clock class="size-5 shrink-0 mt-0.5 text-stone-700" />
						<div>
							<AlertTitle class="font-extrabold">
								{isLoading
									? 'Cargando última información del tendal...'
									: 'Aún no hay lecturas guardadas en el dispositivo ni en el servidor.'}
							</AlertTitle>
						</div>
					</Alert>
				{/if}

				{#if statusNotice}
					<p
						class="rounded-xl border border-stone-300 bg-[#fffdf9] px-3.5 py-2 text-xs font-semibold text-stone-800"
					>
						{statusNotice}
					</p>
				{/if}
			</section>

			<!-- TARJETA PROTAGONISTA SUPERIOR (Opción A): Semáforo Orientativo del Tendal -->
			<Card class="border-2 shadow-sm {heroClasses}">
				<CardContent class="p-4 sm:p-5">
					<div class="flex flex-col md:flex-row md:items-center gap-4">
						<div class="flex items-center gap-3.5">
							<div
								class="size-14 sm:size-16 rounded-2xl flex items-center justify-center shrink-0 shadow-xs {heroIconBox}"
							>
								{#if evaluation.level === 'RIESGO_ALTO'}
									<ShieldAlert class="size-8 sm:size-9" />
								{:else if evaluation.level === 'PRECAUCION'}
									<AlertTriangle class="size-8 sm:size-9" />
								{:else}
									<ShieldCheck class="size-8 sm:size-9" />
								{/if}
							</div>
							<div>
								<p class="text-[11px] font-extrabold uppercase tracking-wider opacity-85">
									Semáforo Orientativo del Tendal
								</p>
								<p class="text-2xl sm:text-3xl font-black tracking-tight leading-none mt-1">
									{levelLabel(evaluation.level)}
								</p>
							</div>
						</div>

						<!-- Botones táctiles grandes (min-h-12) -->
						<div class="md:ml-auto grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full md:w-auto">
							<Button
								size="lg"
								class="min-h-12 w-full bg-[#3d2314] hover:bg-[#52301c] text-[#fdf8f0] font-extrabold shadow-xs"
								onclick={() => void loadDashboard()}
								disabled={isLoading}
							>
								<RefreshCw class="size-4 {isLoading ? 'animate-spin' : ''}" />
								{isLoading ? 'Actualizando...' : 'Actualizar ahora'}
							</Button>
							<Button
								size="lg"
								variant="outline"
								class="min-h-12 w-full border-2 border-[#3d2314] bg-[#fffdf9] text-[#3d2314] hover:bg-amber-50 font-extrabold"
								onclick={() => void handleRefreshForecast()}
								disabled={isRefreshingForecast || !isOnline}
							>
								<CloudRain class="size-4" />
								{isRefreshingForecast ? 'Consultando...' : 'Refrescar pronóstico'}
							</Button>
						</div>
					</div>

					<!-- Motivos explicables (reglas deterministas sin caja negra) -->
					<div class="mt-4 rounded-xl border border-stone-300/90 bg-[#fffdf9]/95 p-3.5">
						<p class="text-[11px] font-extrabold uppercase tracking-wider text-stone-700">
							Motivos explicables (reglas deterministas)
						</p>
						<ul class="mt-2 space-y-1.5 text-sm font-bold text-stone-950 list-disc pl-5">
							{#each evaluation.reasons as reason}
								<li>{reason}</li>
							{/each}
						</ul>
					</div>
				</CardContent>
			</Card>

			<!-- GRILLA BENTO 2 COLUMNAS: 1. Observación Local (Verde Bosque) vs 2. Pronóstico Externo (Terracota) -->
			<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<!-- TARJETA 1: OBSERVACIÓN LOCAL DEL TENDAL (NODO IoT) -->
				<Card
					aria-labelledby="card-local-title"
					class="border-2 border-emerald-900 bg-[#fffdf9] overflow-hidden shadow-sm"
				>
					<div
						class="bg-emerald-900 text-white px-4 py-3 flex flex-wrap items-center justify-between gap-2"
					>
						<div class="flex items-center gap-2 min-w-0">
							<Leaf class="size-4 text-emerald-300 shrink-0" />
							<h2 id="card-local-title" class="text-sm sm:text-base font-extrabold tracking-wide truncate">
								1. Observación Local del Tendal
							</h2>
						</div>
						<Badge class="bg-emerald-200 text-emerald-950 border-0 font-extrabold text-[11px]">
							Origen: Nodo IoT Local
						</Badge>
					</div>

					<CardContent class="p-4 space-y-3">
						{#if observation}
							{#if freshness.isStale}
								<Alert variant="destructive" class="p-3 border-2 border-[#9a2a1e] bg-red-100">
									<AlertTriangle class="size-4 shrink-0 mt-0.5 text-[#9a2a1e]" />
									<AlertDescription class="text-xs font-extrabold text-[#7f1d1d]">
										DATO ANTIGUO ({freshness.humanAge}): Esta medición supera los {STALE_THRESHOLD_MINUTES}
										min. No asumir como lectura actual.
									</AlertDescription>
								</Alert>
							{/if}

							<div class="grid grid-cols-2 gap-2.5">
								<div class="rounded-xl border border-stone-300 bg-[#f7f2ea] p-3">
									<div class="flex items-center gap-1.5 text-xs font-extrabold text-stone-700">
										<Thermometer class="size-3.5 text-[#b45309]" />
										Temperatura
									</div>
									<p class="mt-1.5 text-2xl sm:text-3xl font-black text-stone-950 tabular-nums">
										{formatNumber(observation.temperature_c, 1)}<span class="text-base font-bold">
											°C</span
										>
									</p>
								</div>

								<div class="rounded-xl border border-stone-300 bg-[#f7f2ea] p-3">
									<div class="flex items-center gap-1.5 text-xs font-extrabold text-stone-700">
										<Droplets class="size-3.5 text-emerald-800" />
										Humedad
									</div>
									<p class="mt-1.5 text-2xl sm:text-3xl font-black text-stone-950 tabular-nums">
										{formatNumber(observation.humidity_pct, 1)}<span class="text-base font-bold">
											%</span
										>
									</p>
								</div>

								<div
									class="col-span-2 rounded-xl border border-stone-300 bg-[#f7f2ea] p-3 flex flex-wrap items-center justify-between gap-2"
								>
									<div>
										<div class="flex items-center gap-1.5 text-xs font-extrabold text-stone-700">
											<CloudRain class="size-3.5 text-[#9a2a1e]" />
											Lluvia observada en tendal
										</div>
										<p class="mt-1 text-2xl font-black text-stone-950 tabular-nums">
											{formatNumber(observation.rain_mm, 2)}
											<span class="text-base font-bold">mm</span>
										</p>
									</div>
									<Badge variant="outline" class="border-stone-400 bg-white font-mono text-[11px] font-bold">
										{observation.rain_tips} tips · {observation.sync_mode}
									</Badge>
								</div>
							</div>

							<!-- Trazabilidad obligatoria de la observación local -->
							<div
								class="rounded-xl border border-stone-300 bg-stone-100 px-3 py-2.5 text-xs font-semibold text-stone-900 space-y-1"
							>
								<p class="flex items-center gap-1.5">
									<Radio class="size-3.5 text-emerald-800 shrink-0" />
									<span>
										<span class="font-extrabold">Origen:</span> Nodo IoT Local ·
										<span class="font-mono font-bold">{observation.node_id}</span>
										{#if observation.lot_code}
											· Lote <span class="font-mono font-bold">{observation.lot_code}</span>
										{/if}
									</span>
								</p>
								<p>
									<span class="font-extrabold">Capturado:</span>
									{formatDateTime(observation.captured_at)} ({freshness.humanAge})
								</p>
								<p class="text-[11px] text-stone-700">
									Estado sensor: <span class="font-mono font-bold">{observation.sensor_status}</span>
								</p>
							</div>
						{:else}
							<p class="text-sm font-bold text-stone-800">
								Sin lectura local del Nodo IoT disponible todavía.
							</p>
						{/if}
					</CardContent>
				</Card>

				<!-- TARJETA 2: PRONÓSTICO EXTERNO (OPEN-METEO) — TERRACOTA Y SEPARADA -->
				<Card
					aria-labelledby="card-forecast-title"
					class="border-2 border-[#7c2d12] bg-[#fffdf9] overflow-hidden shadow-sm"
				>
					<div
						class="bg-[#7c2d12] text-[#fdf8f0] px-4 py-3 flex flex-wrap items-center justify-between gap-2"
					>
						<div class="min-w-0">
							<h2
								id="card-forecast-title"
								class="text-sm sm:text-base font-extrabold tracking-wide flex items-center gap-2"
							>
								<CloudRain class="size-4 text-amber-300 shrink-0" />
								<span class="truncate">2. Pronóstico Externo (2 h)</span>
							</h2>
							<p class="text-[10px] font-bold uppercase tracking-wider text-amber-200">
								Fuente remota independiente del sensor local
							</p>
						</div>
						<Badge class="bg-amber-200 text-stone-950 border-0 font-extrabold text-[11px]">
							Origen: Open-Meteo
						</Badge>
					</div>

					<CardContent class="p-4 space-y-3">
						{#if forecast}
							<div class="grid grid-cols-2 gap-2.5">
								<div class="rounded-xl border border-amber-300 bg-amber-50 p-3">
									<p class="text-xs font-extrabold text-amber-950">Prob. de lluvia</p>
									<p class="mt-1.5 text-2xl sm:text-3xl font-black text-[#7c2d12] tabular-nums">
										{forecast.precip_prob_pct ?? '—'}<span class="text-base font-bold"> %</span>
									</p>
								</div>

								<div class="rounded-xl border border-amber-300 bg-amber-50 p-3">
									<p class="text-xs font-extrabold text-amber-950">Lluvia prevista</p>
									<p class="mt-1.5 text-2xl sm:text-3xl font-black text-[#7c2d12] tabular-nums">
										{formatNumber(forecast.precip_expected_mm, 2)}<span class="text-base font-bold">
											mm</span
										>
									</p>
								</div>

								<div
									class="col-span-2 rounded-xl border border-amber-200 bg-[#faf5ec] px-3 py-2.5 flex items-center justify-between gap-2"
								>
									<span class="text-xs font-extrabold uppercase text-stone-700">Categoría</span>
									<Badge variant="warning" class="font-extrabold">
										{formatForecastCategory(forecast.forecast_category)}
									</Badge>
								</div>
							</div>

							<!-- Trazabilidad obligatoria del pronóstico externo -->
							<div
								class="rounded-xl border border-amber-200 bg-[#faf5ec] px-3 py-2.5 text-xs font-semibold text-stone-900 space-y-1"
							>
								<p>
									<span class="font-extrabold">Origen:</span>
									{forecast.source_name} ({forecast.location_name || 'Tarapoto, San Martín'})
								</p>
								<p>
									<span class="font-extrabold">Emitido:</span>
									{formatDateTime(forecast.issued_at)}
								</p>
								<p>
									<span class="font-extrabold">Vigencia:</span> hasta
									{formatDateTime(forecast.valid_until)}
								</p>
							</div>
						{:else}
							<Alert class="border-2 border-dashed border-amber-700 bg-amber-50">
								<CloudRain class="size-4 shrink-0 mt-0.5 text-[#7c2d12]" />
								<AlertDescription class="font-bold text-stone-900">
									{#if !isOnline || usingCachedFallback}
										Pronóstico no disponible sin conexión
									{:else}
										Sin pronóstico externo vigente. Usa «Refrescar pronóstico» para consultar
										Open-Meteo (Tarapoto, San Martín).
									{/if}
								</AlertDescription>
							</Alert>
						{/if}
					</CardContent>
				</Card>
			</div>

			<!-- HISTORIAL RECIENTE: Grilla compacta de 2 columnas (incluso en móvil 360px) -->
			<Card class="border-2 border-stone-300 bg-[#fffdf9] shadow-xs">
				<CardHeader class="p-4 pb-3 border-b border-stone-200">
					<div class="flex items-center justify-between gap-2">
						<CardTitle class="text-sm sm:text-base font-extrabold uppercase tracking-wide text-[#3d2314]">
							Historial Reciente (Nodo IoT Local)
						</CardTitle>
						<Badge variant="outline" class="border-stone-400 text-stone-800 font-bold">
							{recentHistoryDesc.length} registros
						</Badge>
					</div>
				</CardHeader>
				<CardContent class="p-3 sm:p-4">
					{#if recentHistoryDesc.length > 0}
						<div class="grid grid-cols-2 gap-2 sm:gap-2.5">
							{#each recentHistoryDesc as item (item.reading_uuid)}
								{@const itemFresh = computeDataFreshness(
									item.captured_at,
									nowMs,
									STALE_THRESHOLD_MINUTES
								)}
								<div
									class="rounded-xl border border-stone-300 bg-[#f7f2ea] p-2.5 sm:p-3 flex flex-col justify-between gap-1.5 min-w-0"
								>
									<div class="flex items-center justify-between gap-1">
										<span class="text-[11px] font-mono font-extrabold text-stone-800 truncate">
											{formatShortTime(item.captured_at)}
										</span>
										{#if itemFresh.isStale}
											<Badge variant="destructive" class="px-1.5 py-0 text-[9px] font-extrabold">
												Antiguo
											</Badge>
										{/if}
									</div>

									<p class="text-xs sm:text-sm font-black text-stone-950 tabular-nums leading-snug">
										{formatNumber(item.temperature_c, 1)}°C · {formatNumber(item.humidity_pct, 1)}%
									</p>

									<div class="flex items-center justify-between gap-1 pt-0.5 border-t border-stone-200">
										<span class="text-[11px] font-bold text-stone-700 tabular-nums">
											{formatNumber(item.rain_mm, 1)} mm
										</span>
										<Badge
											variant={item.sync_mode === 'ONLINE' ? 'success' : 'warning'}
											class="px-1.5 py-0 text-[9px] font-mono font-bold"
										>
											{item.sync_mode === 'OFFLINE_BATCH' ? 'OFFLINE' : item.sync_mode}
										</Badge>
									</div>
								</div>
							{/each}
						</div>
					{:else}
						<p class="text-sm font-semibold text-stone-700">
							Sin historial local registrado en este dispositivo todavía.
						</p>
					{/if}
				</CardContent>
			</Card>
		</div>
	</main>

	<!-- Salvaguarda ética permanente en identidad cacao oscuro (SIEMPRE visible) -->
	<footer class="mt-6 border-t-4 border-amber-500 bg-[#2b170c] text-[#fdf8f0] px-4 py-4">
		<div class="max-w-5xl mx-auto">
			<p class="text-xs font-extrabold uppercase tracking-wider text-amber-300">
				Salvaguarda ética y alcance del sistema
			</p>
			<p class="mt-1 text-xs sm:text-sm font-semibold leading-relaxed text-stone-200">
				{ETHICAL_FOOTER_TEXT}
			</p>
		</div>
	</footer>
</div>
