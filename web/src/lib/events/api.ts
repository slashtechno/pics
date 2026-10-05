import '$lib/api/client';
import {
	createEventApiEventsPost,
	deleteEventApiEventsEventIdDelete,
	listEventsApiEventsGet,
	readEventApiEventsEventIdGet,
	restoreEventApiEventsEventIdRestorePost,
	newRandomAddressApiEventsEventIdNewAddressPost,
	updateEventApiEventsEventIdPatch,
	dropPendingUploadsApiEventsEventIdPendingDelete
} from '$lib/api/hub/sdk.gen';
import type { EventOut, EventPatch } from '$lib/api/hub/types.gen';

export type { EventOut };

export const listEvents = () => listEventsApiEventsGet({ throwOnError: true });

/** The event's cover thumbnail: the photo you picked, or whichever it shows right now. */
export const coverUrl = (id: number) => `/api/photos/${id}/preview/thumb`;
export const getEvent = (id: number) => readEventApiEventsEventIdGet({ path: { event_id: id }, throwOnError: true });
export const createEvent = (name: string, date: string) =>
	createEventApiEventsPost({ body: { name, date }, throwOnError: true });
export const updateEvent = (id: number, patch: EventPatch) =>
	updateEventApiEventsEventIdPatch({ path: { event_id: id }, body: patch, throwOnError: true });
export const newAddress = (id: number) =>
	newRandomAddressApiEventsEventIdNewAddressPost({ path: { event_id: id }, throwOnError: true });
export const deleteEvent = (id: number, confirmed: string) =>
	deleteEventApiEventsEventIdDelete({ path: { event_id: id }, query: { confirmed }, throwOnError: true });
export const dropPending = (id: number) =>
	dropPendingUploadsApiEventsEventIdPendingDelete({ path: { event_id: id }, throwOnError: true });
export const listDeletedEvents = () =>
	listEventsApiEventsGet({ query: { include_deleted: true }, throwOnError: true });
export const restoreEvent = (id: number) =>
	restoreEventApiEventsEventIdRestorePost({ path: { event_id: id }, throwOnError: true });
export type { DeletedEventOut, EventPatch } from '$lib/api/hub/types.gen';

export type PendingForecast = { arrived: number; forgotten: number; doomed: string[] };

/** What "Forget the unfinished uploads" will do, checked against the NAS before the owner confirms. */
export const pendingForecast = (id: number) => {
	const r = fetch(`/api/events/${id}/pending`);
	return r.then((a) => a.json()) as unknown as Promise<PendingForecast>;
};
