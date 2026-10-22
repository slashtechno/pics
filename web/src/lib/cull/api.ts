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
		body: { trash_count: plan.trash_count, restore_count: plan.restore_count },
		throwOnError: true
	});

// Images load straight from these URLs in <img> tags; the session cookie authenticates them.
export const thumbUrl = (id: number) => `/api/photos/${id}/preview/thumb`;
export const largeUrl = (id: number) => `/api/photos/${id}/preview/large`;
/** The full-size JPEG for zooming: the camera's, else the one embedded in the RAW. */
export const fullUrl = (id: number) => `/api/photos/${id}/full`;