import '$lib/api/client';
import { exportOneApiPhotosPhotoIdExportTargetGet } from '$lib/api/hub/sdk.gen';
import type { PhotoOut } from '$lib/api/hub/types.gen';

/** full: the camera JPEG untouched (Google Photos). instagram: 2048 px, metadata stripped. */
export type ExportTarget = 'full' | 'instagram';

/** The server skips photos without a JPEG on the NAS and always skips rejects; this mirrors that for counts. */
export const canExport = (p: PhotoOut) =>
	p.decision !== 'reject' && p.files.some((f) => f.kind === 'jpeg' && (f.state === 'present' || f.state === 'trashed'));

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
