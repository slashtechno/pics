import '$lib/api/client';
import {
	applyPlanApiEventsEventIdApplyPost,
	bulkUpdateApiPhotosBulkPost,
	listPhotosApiEventsEventIdPhotosGet,
	showPlanApiEventsEventIdPlanGet,
	updatePhotoApiPhotosPhotoIdPatch
} from '$lib/api/hub/sdk.gen';
import type { BulkPatch, Decision, PhotoOut, PhotoPatch, PlanOut } from '$lib/api/hub/types.gen';
import type { Sort } from '$lib/sort';

export type { Decision, PhotoOut, PlanOut };

export const listPhotos = (eventId: number, sort: Sort) =>
	listPhotosApiEventsEventIdPhotosGet({ path: { event_id: eventId }, query: { sort }, throwOnError: true });
export const updatePhoto = (id: number, patch: PhotoPatch) =>
	updatePhotoApiPhotosPhotoIdPatch({ path: { photo_id: id }, body: patch, throwOnError: true });
export const bulkUpdate = (patch: BulkPatch) => bulkUpdateApiPhotosBulkPost({ body: patch, throwOnError: true });
export const getPlan = (eventId: number) =>
	showPlanApiEventsEventIdPlanGet({ path: { event_id: eventId }, throwOnError: true });
export const applyPlan = (eventId: number, plan: PlanOut) =>
	applyPlanApiEventsEventIdApplyPost({
		path: { event_id: eventId },
		body: { trash_count: plan.trash_count, restore_count: plan.restore_count, token: plan.token },
		throwOnError: true
	});

// Images load straight from these URLs in <img> tags; the session cookie authenticates them.
// `v` is the photo's preview_rev: it changes when the previews are cut again, so a URL that has it is cached for good.
// Callers that only know an id (an event's cover, the activity page) leave it off and the server checks each time.
export const thumbUrl = (id: number, v?: string) => `/api/photos/${id}/preview/thumb${v ? `?v=${v}` : ''}`;
export const largeUrl = (id: number, v?: string) => `/api/photos/${id}/preview/large${v ? `?v=${v}` : ''}`;
export const fullUrl = (id: number, v?: string) => `/api/photos/${id}/full${v ? `?v=${v}` : ''}`;
