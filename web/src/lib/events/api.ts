import '$lib/api/client';
import {
	createEventApiEventsPost,
	deleteEventApiEventsEventIdDelete,
	listEventsApiEventsGet,
	readEventApiEventsEventIdGet,
	restoreEventApiEventsEventIdRestorePost,
	newRandomAddressApiEventsEventIdNewAddressPost,
	updateEventApiEventsEventIdPatch,
	dropPendingUploadsApiEventsEventIdPendingDelete,
	forecastPendingApiEventsEventIdPendingGet
} from '$lib/api/hub/sdk.gen';
import type { EventOut, EventPatch, PendingForecast } from '$lib/api/hub/types.gen';

export type { EventOut, EventPatch, PendingForecast };

export const listEvents = () => listEventsApiEventsGet({ throwOnError: true });

export const getEvent = (id: number) => readEventApiEventsEventIdGet({ path: { event_id: id }, throwOnError: true });
export const createEvent = (name: string, date: string) =>
	createEventApiEventsPost({ body: { name, date }, throwOnError: true });
export const updateEvent = (id: number, patch: EventPatch) =>
	updateEventApiEventsEventIdPatch({ path: { event_id: id }, body: patch, throwOnError: true });
export const newAddress = (id: number) =>
	newRandomAddressApiEventsEventIdNewAddressPost({ path: { event_id: id }, throwOnError: true });
export const deleteEvent = (id: number, confirmed: string) =>
	deleteEventApiEventsEventIdDelete({ path: { event_id: id }, query: { confirmed }, throwOnError: true });
/** Confirms what the forecast said: the server refuses (409) if the NAS or the event changed since. */
export const dropPending = (id: number, forecast: PendingForecast) =>
	dropPendingUploadsApiEventsEventIdPendingDelete({
		path: { event_id: id },
		query: { arrived: forecast.arrived, forgotten: forecast.forgotten },
		throwOnError: true
	});
export const listDeletedEvents = () =>
	listEventsApiEventsGet({ query: { include_deleted: true }, throwOnError: true });
export const restoreEvent = (id: number) =>
	restoreEventApiEventsEventIdRestorePost({ path: { event_id: id }, throwOnError: true });

/** What "Forget the unfinished uploads" will do, checked against the NAS before the owner confirms. */
export const pendingForecast = (id: number) =>
	forecastPendingApiEventsEventIdPendingGet({ path: { event_id: id }, throwOnError: true });
