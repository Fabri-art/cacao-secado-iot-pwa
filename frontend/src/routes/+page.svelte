<script lang="ts">
	import { onMount } from 'svelte';
	import {
		loadDashboardSnapshot,
		loadLocalReadingsHistory,
		saveDashboardSnapshot
	} from '$lib/db';
	import {
		computeDataFreshness,
		evaluateDryingConditions,
		STALE_THRESHOLD_MINUTES
	} from '$lib/rules';
	import type {
		DashboardPayload,
		DryingEvaluation,
		DryingLevel,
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

	const dateTimeFormatter = new Intl.DateTimeFormat('es-PE', {
		dateStyle: 'short',
		timeStyle: 'medium'
	});

	const timeOnlyFormatter = new Intl.DateTimeFormat('es-PE', {
		hour: '2-digit',
		minute: '2-digit',
		day: '2-digit',
		month: '2-digit'
	});

	function formatDateTime(iso: string | null | undefined): string {
		if (!iso) return '—';
		const parsed = new Date(iso);
		if (Number.isNaN(parsed.getTime())) return '—';
		return dateTimeFormatter.format(parsed);
	}

	function formatShortTime(iso: string): string {
		const parsed = new Date(iso);
		if (Number.isNaN(parsed.getTime())) return '—';
		return timeOnlyFormatter.format(parsed);
	}

	function formatNumber(value: number | null | undefined, digits = 1): string {
		if (value === null || value === undefined || Number.isNaN(value)) return '—';
		return value.toFixed(digits);
	}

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
		(() => {
			if (!observation) return 'empty';
			if (freshness.isStale) return 'stale';
			if (!isOnline || usingCachedFallback) return 'offline_fresh';
			return 'online_fresh';
		})()
	);

	let recentHistoryDesc = $derived([...history].reverse().slice(0, 12));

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

	function levelTitle(level: DryingLevel): string {
		if (level === 'RIESGO_ALTO') return 'RIESGO ALTO';
		if (level === 'PRECAUCION') return 'PRECAUCIÓN';
		return 'FAVORABLE';
	}

	function levelStyle(level: DryingLevel): string {
		if (level === 'RIESGO_ALTO') {
			return 'bg-red-700 text-white border-red-950';
		}
		if (level === 'PRECAUCION') {
			return 'bg-amber-400 text-slate-950 border-amber-900';
		}
		return 'bg-emerald-700 text-white border-emerald-950';
	}

	function formatForecastCategory(category: string | null | undefined): string {
		if (!category) return 'Sin categoría';
		return category.replaceAll('_', ' ');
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

<div class="min-h-screen flex flex-col bg-slate-100 text-slate-950">
	<!-- Cabecera institucional de alto contraste -->
	<header class="bg-[#003366] text-white border-b-4 border-amber-400 px-4 py-4 shadow-md">
		<div class="max-w-3xl mx-auto flex items-center justify-between gap-3">
			<div>
				<p class="text-xs font-bold uppercase tracking-wider text-amber-300">
					San Martín, Perú · Monitoreo de Secado
				</p>
				<h1 class="text-xl sm:text-2xl font-extrabold leading-tight">CacaoSecado San Martín</h1>
			</div>
			<span
				class="shrink-0 rounded-full px-3 py-1 text-xs font-extrabold uppercase tracking-wide border-2 {isOnline &&
				!usingCachedFallback
					? 'bg-emerald-500 text-slate-950 border-white'
					: 'bg-amber-300 text-slate-950 border-white'}"
			>
				{isOnline && !usingCachedFallback ? 'En línea' : 'Sin conexión'}
			</span>
		</div>
	</header>

	<!-- Banner superior de estado (3 estados: Verde / Ámbar / Rojo > 45 min) -->
	<section aria-live="polite" class="px-4 pt-4">
		<div class="max-w-3xl mx-auto">
			{#if bannerState === 'stale'}
				<div
					role="alert"
					class="rounded-xl border-2 border-red-950 bg-red-700 text-white p-4 shadow-sm"
				>
					<p class="text-sm sm:text-base font-extrabold uppercase tracking-wide">
						⚠ Mostrando última lectura guardada — Dato antiguo, puede no reflejar el clima actual
					</p>
					<p class="mt-1 text-sm font-semibold text-red-100">
						Antigüedad de lectura local: {freshness.humanAge} (supera el límite de {STALE_THRESHOLD_MINUTES}
						min).
						{#if !isOnline || usingCachedFallback}
							Modo sin conexión activo.
						{/if}
					</p>
				</div>
			{:else if bannerState === 'offline_fresh'}
				<div
					role="status"
					class="rounded-xl border-2 border-amber-950 bg-amber-300 text-slate-950 p-4 shadow-sm"
				>
					<p class="text-sm sm:text-base font-extrabold uppercase tracking-wide">
						Sin conexión — Mostrando última lectura guardada vigente ({freshness.humanAge})
					</p>
					<p class="mt-1 text-xs sm:text-sm font-semibold text-slate-900">
						Copia local en IndexedDB guardada: {formatDateTime(savedAt)}.
					</p>
				</div>
			{:else if bannerState === 'online_fresh'}
				<div
					role="status"
					class="rounded-xl border-2 border-emerald-950 bg-emerald-700 text-white p-4 shadow-sm"
				>
					<p class="text-sm sm:text-base font-extrabold uppercase tracking-wide">
						En línea — Dato local vigente ({freshness.humanAge})
					</p>
					<p class="mt-1 text-xs sm:text-sm font-semibold text-emerald-100">
						Sincronizado y respaldado localmente: {formatDateTime(savedAt)}.
					</p>
				</div>
			{:else}
				<div
					role="status"
					class="rounded-xl border-2 border-slate-900 bg-white text-slate-950 p-4 shadow-sm"
				>
					<p class="text-sm sm:text-base font-extrabold">
						{isLoading
							? 'Cargando última información del tendal...'
							: 'Aún no hay lecturas guardadas en el dispositivo ni en el servidor.'}
					</p>
				</div>
			{/if}

			{#if statusNotice}
				<p
					class="mt-2 rounded-lg border border-slate-400 bg-white px-3 py-2 text-xs font-semibold text-slate-800"
				>
					{statusNotice}
				</p>
			{/if}
		</div>
	</section>

	<main class="flex-1 px-4 py-4">
		<div class="max-w-3xl mx-auto space-y-5">
			<!-- TARJETA 1: OBSERVACIÓN LOCAL (NODO IoT) — ESTRICTAMENTE SEPARADA -->
			<section
				aria-labelledby="card-local-title"
				class="rounded-2xl border-2 border-slate-950 bg-white shadow-sm overflow-hidden"
			>
				<div
					class="bg-emerald-950 text-white px-4 py-3 flex flex-wrap items-center justify-between gap-2"
				>
					<h2 id="card-local-title" class="text-base sm:text-lg font-extrabold tracking-wide">
						1. Observación Local del Tendal
					</h2>
					<span
						class="rounded-md bg-emerald-300 text-slate-950 px-2.5 py-0.5 text-xs font-extrabold uppercase"
					>
						Origen: Nodo IoT Local
					</span>
				</div>

				<div class="p-4 space-y-4">
					{#if observation}
						{#if freshness.isStale}
							<div
								class="rounded-lg border-2 border-red-800 bg-red-100 px-3 py-2 text-xs sm:text-sm font-extrabold text-red-950"
							>
								DATO ANTIGUO ({freshness.humanAge}): Esta medición local supera los {STALE_THRESHOLD_MINUTES}
								minutos. No la asuma como estado actual del tendal.
							</div>
						{/if}

						<div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
							<div class="rounded-xl border-2 border-slate-900 bg-slate-50 p-3">
								<p class="text-xs font-extrabold uppercase text-slate-700">Temperatura</p>
								<p class="mt-1 text-3xl sm:text-4xl font-black text-slate-950">
									{formatNumber(observation.temperature_c, 1)}
									<span class="text-xl font-bold">°C</span>
								</p>
							</div>

							<div class="rounded-xl border-2 border-slate-900 bg-slate-50 p-3">
								<p class="text-xs font-extrabold uppercase text-slate-700">Humedad Relativa</p>
								<p class="mt-1 text-3xl sm:text-4xl font-black text-slate-950">
									{formatNumber(observation.humidity_pct, 1)}
									<span class="text-xl font-bold">%</span>
								</p>
							</div>

							<div class="rounded-xl border-2 border-slate-900 bg-slate-50 p-3">
								<p class="text-xs font-extrabold uppercase text-slate-700">Lluvia Observada</p>
								<p class="mt-1 text-3xl sm:text-4xl font-black text-slate-950">
									{formatNumber(observation.rain_mm, 2)}
									<span class="text-xl font-bold">mm</span>
								</p>
								<p class="mt-0.5 text-xs font-bold text-slate-700">
									Pulsos pluviómetro: {observation.rain_tips}
								</p>
							</div>
						</div>

						<!-- Trazabilidad obligatoria de observación local -->
						<div
							class="rounded-xl border border-slate-400 bg-slate-100 px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-900 space-y-1"
						>
							<p>
								<span class="font-extrabold">Origen:</span> Nodo IoT Local · Nodo
								<span class="font-mono font-bold">{observation.node_id}</span>
								{#if observation.lot_code}
									· Lote <span class="font-mono font-bold">{observation.lot_code}</span>
								{/if}
							</p>
							<p>
								<span class="font-extrabold">Capturado:</span>
								{formatDateTime(observation.captured_at)} ({freshness.humanAge})
							</p>
							<p class="text-xs text-slate-700">
								Modo de sincronización: <span class="font-mono font-bold"
									>{observation.sync_mode}</span
								>
								· Estado sensor: <span class="font-mono font-bold">{observation.sensor_status}</span>
							</p>
						</div>
					{:else}
						<p class="text-sm font-bold text-slate-800">
							Sin lectura local del Nodo IoT disponible todavía.
						</p>
					{/if}
				</div>
			</section>

			<!-- TARJETA 2: PRONÓSTICO EXTERNO (OPEN-METEO) — VISUALMENTE SEPARADA -->
			<section
				aria-labelledby="card-forecast-title"
				class="rounded-2xl border-2 border-[#003366] bg-white shadow-sm overflow-hidden"
			>
				<div
					class="bg-[#003366] text-white px-4 py-3 flex flex-wrap items-center justify-between gap-2"
				>
					<div>
						<h2 id="card-forecast-title" class="text-base sm:text-lg font-extrabold tracking-wide">
							2. Pronóstico Externo (Próximas 2 h)
						</h2>
						<p class="text-[11px] font-bold uppercase tracking-wider text-sky-200">
							Fuente externa independiente del sensor local
						</p>
					</div>
					<span
						class="rounded-md bg-sky-200 text-slate-950 px-2.5 py-0.5 text-xs font-extrabold uppercase"
					>
						Origen: Open-Meteo
					</span>
				</div>

				<div class="p-4 space-y-4">
					{#if forecast}
						<div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
							<div class="rounded-xl border-2 border-[#003366] bg-sky-50 p-3">
								<p class="text-xs font-extrabold uppercase text-sky-950">Prob. de Lluvia</p>
								<p class="mt-1 text-3xl sm:text-4xl font-black text-[#003366]">
									{forecast.precip_prob_pct ?? '—'}
									<span class="text-xl font-bold">%</span>
								</p>
							</div>

							<div class="rounded-xl border-2 border-[#003366] bg-sky-50 p-3">
								<p class="text-xs font-extrabold uppercase text-sky-950">Lluvia Prevista</p>
								<p class="mt-1 text-3xl sm:text-4xl font-black text-[#003366]">
									{formatNumber(forecast.precip_expected_mm, 2)}
									<span class="text-xl font-bold">mm</span>
								</p>
							</div>

							<div class="rounded-xl border-2 border-[#003366] bg-sky-50 p-3">
								<p class="text-xs font-extrabold uppercase text-sky-950">Categoría</p>
								<p class="mt-2 text-base sm:text-lg font-black text-[#003366] leading-snug">
									{formatForecastCategory(forecast.forecast_category)}
								</p>
							</div>
						</div>

						<!-- Trazabilidad obligatoria de pronóstico externo -->
						<div
							class="rounded-xl border border-sky-300 bg-sky-50 px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-900 space-y-1"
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
								<span class="font-extrabold">Vigencia:</span> hasta {formatDateTime(
									forecast.valid_until
								)}
							</p>
						</div>
					{:else}
						<div
							class="rounded-xl border-2 border-dashed border-sky-800 bg-sky-50 p-4 text-sm font-bold text-slate-900"
						>
							{#if !isOnline || usingCachedFallback}
								Pronóstico no disponible sin conexión
							{:else}
								Sin pronóstico externo vigente. Usa «Refrescar pronóstico» para consultar Open-Meteo
								(Tarapoto, San Martín).
							{/if}
						</div>
					{/if}
				</div>
			</section>

			<!-- TARJETA 3: INTERPRETACIÓN EXPLICABLE E HISTORIAL RECIENTE -->
			<section
				aria-labelledby="card-eval-title"
				class="rounded-2xl border-2 border-slate-950 bg-white shadow-sm overflow-hidden"
			>
				<div class="bg-slate-900 text-white px-4 py-3 flex flex-wrap items-center justify-between gap-2">
					<h2 id="card-eval-title" class="text-base sm:text-lg font-extrabold tracking-wide">
						3. Interpretación Explicable e Historial
					</h2>
					<span class="text-xs font-bold uppercase tracking-wider text-slate-300">
						Reglas deterministas
					</span>
				</div>

				<div class="p-4 space-y-4">
					<!-- Semáforo de alerta -->
					<div class="rounded-xl border-2 p-4 {levelStyle(evaluation.level)}">
						<p class="text-xs font-extrabold uppercase tracking-widest opacity-90">
							Estado orientativo del tendal
						</p>
						<p class="mt-1 text-2xl sm:text-3xl font-black tracking-wide">
							{levelTitle(evaluation.level)}
						</p>
					</div>

					<!-- Motivos explicables -->
					<div class="rounded-xl border-2 border-slate-300 bg-slate-50 p-3.5">
						<h3 class="text-xs font-extrabold uppercase tracking-wider text-slate-800">
							Motivos de la clasificación (sin caja negra)
						</h3>
						<ul class="mt-2 list-disc pl-5 space-y-1.5 text-sm font-bold text-slate-950">
							{#each evaluation.reasons as reason}
								<li>{reason}</li>
							{/each}
						</ul>
					</div>

					<!-- Acciones de actualización -->
					<div class="flex flex-col sm:flex-row gap-2.5">
						<button
							type="button"
							onclick={() => void loadDashboard()}
							disabled={isLoading}
							class="flex-1 rounded-xl border-2 border-slate-950 bg-[#003366] px-4 py-3 text-sm sm:text-base font-extrabold text-white active:scale-[0.99] disabled:opacity-60 cursor-pointer"
						>
							{isLoading ? 'Actualizando...' : 'Actualizar ahora'}
						</button>

						<button
							type="button"
							onclick={() => void handleRefreshForecast()}
							disabled={isRefreshingForecast || !isOnline}
							class="flex-1 rounded-xl border-2 border-[#003366] bg-white px-4 py-3 text-sm sm:text-base font-extrabold text-[#003366] active:scale-[0.99] disabled:opacity-50 cursor-pointer"
						>
							{isRefreshingForecast ? 'Consultando Open-Meteo...' : 'Refrescar pronóstico'}
						</button>
					</div>

					<!-- Tabla compacta de últimas lecturas locales guardadas -->
					<div class="pt-2">
						<div class="flex items-center justify-between gap-2 mb-2">
							<h3 class="text-sm font-extrabold uppercase tracking-wide text-slate-900">
								Historial Reciente (Nodo IoT Local)
							</h3>
							<span class="text-xs font-bold text-slate-700">
								{recentHistoryDesc.length} lecturas
							</span>
						</div>

						{#if recentHistoryDesc.length > 0}
							<div class="overflow-x-auto rounded-xl border-2 border-slate-900">
								<table class="w-full text-left text-xs sm:text-sm border-collapse">
									<thead class="bg-slate-900 text-white">
										<tr>
											<th class="px-2.5 py-2 font-extrabold">Capturado</th>
											<th class="px-2.5 py-2 font-extrabold">Temp</th>
											<th class="px-2.5 py-2 font-extrabold">HR</th>
											<th class="px-2.5 py-2 font-extrabold">Lluvia</th>
											<th class="px-2.5 py-2 font-extrabold">Sync</th>
										</tr>
									</thead>
									<tbody class="divide-y divide-slate-300 bg-white font-semibold">
										{#each recentHistoryDesc as item (item.reading_uuid)}
											<tr class="odd:bg-slate-50">
												<td class="px-2.5 py-2 whitespace-nowrap font-mono text-xs">
													{formatShortTime(item.captured_at)}
												</td>
												<td class="px-2.5 py-2 whitespace-nowrap">
													{formatNumber(item.temperature_c, 1)} °C
												</td>
												<td class="px-2.5 py-2 whitespace-nowrap">
													{formatNumber(item.humidity_pct, 1)} %
												</td>
												<td class="px-2.5 py-2 whitespace-nowrap">
													{formatNumber(item.rain_mm, 1)} mm
												</td>
												<td class="px-2.5 py-2 whitespace-nowrap font-mono text-[11px]">
													{item.sync_mode}
												</td>
											</tr>
										{/each}
									</tbody>
								</table>
							</div>
						{:else}
							<p class="text-xs sm:text-sm font-semibold text-slate-700">
								Sin historial local registrado en este dispositivo todavía.
							</p>
						{/if}
					</div>
				</div>
			</section>
		</div>
	</main>

	<!-- Salvaguarda ética permanente (SIEMPRE visible) -->
	<footer class="mt-6 border-t-4 border-[#003366] bg-slate-950 text-white px-4 py-4">
		<div class="max-w-3xl mx-auto">
			<p class="text-xs font-extrabold uppercase tracking-wider text-amber-300">
				Salvaguarda ética y alcance del sistema
			</p>
			<p class="mt-1 text-xs sm:text-sm font-semibold leading-relaxed text-slate-100">
				Herramienta de apoyo meteorológico orientativo. No mide la humedad interna del grano ni
				determina automáticamente el término del secado.
			</p>
		</div>
	</footer>
</div>
