import Dexie, { type Table } from 'dexie';
import type { CachedDashboardRecord, DashboardPayload, ObservationRecord } from './types';

export class CacaoOfflineDB extends Dexie {
	latestDashboard!: Table<CachedDashboardRecord, string>;
	readingsHistory!: Table<ObservationRecord, string>;

	constructor() {
		super('CacaoSecadoOfflineDB');
		this.version(1).stores({
			latestDashboard: 'id',
			readingsHistory: 'reading_uuid, captured_at, node_id'
		});
	}
}

export const offlineDb = new CacaoOfflineDB();

const LATEST_DASHBOARD_KEY = 'latest';

export async function saveDashboardSnapshot(
	payload: DashboardPayload,
	savedAt: string = new Date().toISOString()
): Promise<void> {
	await offlineDb.transaction(
		'rw',
		offlineDb.latestDashboard,
		offlineDb.readingsHistory,
		async () => {
			await offlineDb.latestDashboard.put({
				id: LATEST_DASHBOARD_KEY,
				payload,
				savedAt
			});

			const localReadings: ObservationRecord[] = [...payload.history];
			if (payload.observation) {
				localReadings.push(payload.observation);
			}
			if (localReadings.length > 0) {
				await offlineDb.readingsHistory.bulkPut(localReadings);
			}
		}
	);
}

export async function loadDashboardSnapshot(): Promise<CachedDashboardRecord | null> {
	const record = await offlineDb.latestDashboard.get(LATEST_DASHBOARD_KEY);
	return record ?? null;
}

export async function loadLocalReadingsHistory(limit = 24): Promise<ObservationRecord[]> {
	const recentDesc = await offlineDb.readingsHistory
		.orderBy('captured_at')
		.reverse()
		.limit(limit)
		.toArray();
	return recentDesc.reverse();
}
