import '$lib/api/client';
import { eventStatsApiEventsEventIdStatsGet } from '$lib/api/hub/sdk.gen';
import type { EventStats } from '$lib/api/hub/types.gen';

export type { EventStats };

export const eventStats = (id: number, days: number) =>
	eventStatsApiEventsEventIdStatsGet({ path: { event_id: id }, query: { days }, throwOnError: true });
