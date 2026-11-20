import '$lib/api/client';
import {
	browseApiImportBrowseGet,
	createEventApiImportEventsPost,
	eventsApiImportEventsGet,
	getStatusApiImportStatusGet,
	infoApiImportInfoGet,
	scanApiImportScanPost,
	sourcesApiImportSourcesGet,
	startApiImportStartPost,
	stopApiImportStopPost
} from '$lib/api/importer/sdk.gen';
import type { BrowseOut, HubEvent, ScanOut, Source, Status } from '$lib/api/importer/types.gen';

export type { BrowseOut, HubEvent, ScanOut, Source, Status };

/** Whether the import is still working (the page keeps polling, and "Stop" shows). */
export const isRunning = (s: Status | null | undefined) => ['scanning', 'analyzing', 'uploading'].includes(s?.phase ?? '');

export const info = () => infoApiImportInfoGet({ throwOnError: true });
export const sources = () => sourcesApiImportSourcesGet({ throwOnError: true });
export const browse = (path = '') => browseApiImportBrowseGet({ query: { path: path || undefined }, throwOnError: true });
export const scan = (path: string) => scanApiImportScanPost({ body: { path }, throwOnError: true });
export const hubEvents = () => eventsApiImportEventsGet({ throwOnError: true });
export const createHubEvent = (name: string, date: string) =>
	createEventApiImportEventsPost({ body: { name, date }, throwOnError: true });
export const start = (path: string, eventId: number, subfolder = '', mirror = false, reimport = false) =>
	startApiImportStartPost({ body: { path, event_id: eventId, subfolder, mirror, reimport }, throwOnError: true });
export const status = () => getStatusApiImportStatusGet({ throwOnError: true });
export const stopImport = () => stopApiImportStopPost({ throwOnError: true });
