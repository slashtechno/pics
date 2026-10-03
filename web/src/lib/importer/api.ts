import '$lib/api/client';
import {
	createEventApiImportEventsPost,
	eventsApiImportEventsGet,
	getStatusApiImportStatusGet,
	infoApiImportInfoGet,
	scanApiImportScanPost,
	sourcesApiImportSourcesGet,
	startApiImportStartPost
} from '$lib/api/importer/sdk.gen';
import type { HubEvent, ScanOut, Source, Status } from '$lib/api/importer/types.gen';

export type { HubEvent, ScanOut, Source, Status };

export const info = () => infoApiImportInfoGet({ throwOnError: true });
export const sources = () => sourcesApiImportSourcesGet({ throwOnError: true });
export const scan = (path: string) => scanApiImportScanPost({ body: { path }, throwOnError: true });
export const hubEvents = () => eventsApiImportEventsGet({ throwOnError: true });
export const createHubEvent = (name: string, date: string) =>
	createEventApiImportEventsPost({ body: { name, date }, throwOnError: true });
export const start = (path: string, eventId: number) =>
	startApiImportStartPost({ body: { path, event_id: eventId }, throwOnError: true });
export const status = () => getStatusApiImportStatusGet({ throwOnError: true });
