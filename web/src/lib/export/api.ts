import '$lib/api/client';
import { exportOneApiPhotosPhotoIdExportTargetGet } from '$lib/api/hub/sdk.gen';
import type { PhotoOut } from '$lib/api/hub/types.gen';

/** full: the camera file untouched. small: the app's one reduced size (2400), metadata modified. */
export type ExportTarget = 'full' | 'small';

/** The server skips photos without a file on the NAS (export/routes.py has_exportable_file) and always
 *  skips rejects; this mirrors that for counts. A trashed same-kind row doesn't count: only what's
 *  actually on the photos volume exports. */
export const canExport = (p: PhotoOut) =>
	p.decision !== 'reject' && p.files.some((f) => f.state === 'present');

/** A zip of the matching photos. A plain link: the browser streams it to disk with the session cookie. */
export const zipUrl = (eventId: number, target: ExportTarget, pick: { minRating: number } | { ids: number[] }) =>
	`/api/events/${eventId}/export?target=${target}&` +
	('ids' in pick ? `ids=${pick.ids.join(',')}` : `min_rating=${pick.minRating}`);

export const photoExportUrl = (id: number, target: ExportTarget) => `/api/photos/${id}/export/${target}`;

export const fetchPhotoExport = (id: number, target: ExportTarget) =>
	exportOneApiPhotosPhotoIdExportTargetGet({
		path: { photo_id: id, target },
		parseAs: 'blob',
		throwOnError: true
	}) as unknown as Promise<Blob>;
