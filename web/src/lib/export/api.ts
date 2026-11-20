import '$lib/api/client';
import { exportApiEventsEventIdExportGet } from '$lib/api/hub/sdk.gen';
import type { PhotoOut } from '$lib/api/hub/types.gen';

/** What to take out. `reduce`, `watermark` and `hidden_mark` draw the JPEG again (camera metadata is lost
 *  with it); with none of them it is the camera file as stored. The RAW is always the stored file. */
export type ExportOptions = { raw: boolean; jpeg: boolean; reduce: boolean; watermark: boolean; hidden_mark: boolean };

/** Which photos: the one in the loupe, the picked ones, rated at least N, or everything not rejected. */
export type ExportScope = 'current' | 'selected' | 'rated' | 'all';
type ExportPick = { minRating: number } | { ids: number[] };

/** The camera JPEG as it is: what the E key downloads. */
export const UNTOUCHED_JPEG: ExportOptions = { raw: false, jpeg: true, reduce: false, watermark: false, hidden_mark: false };

/** Has a file of this kind (any kind, if none is given) on the photos volume. A trashed file doesn't count. */
export const onNas = (p: PhotoOut, kind?: string) =>
	p.files.some((f) => f.state === 'present' && (!kind || f.kind === kind));

/** What the server will include (export/routes.py): never a reject, and a JPEG from any file on the NAS
 *  (a RAW-only photo gives the one inside the RAW), a RAW only from a RAW. */
export const canExport = (p: PhotoOut, o: Pick<ExportOptions, 'raw' | 'jpeg'> = { raw: true, jpeg: true }) =>
	p.decision !== 'reject' && ((o.jpeg && onNas(p)) || (o.raw && onNas(p, 'raw')));

/** A plain link: the browser streams it to disk with the session cookie. One file comes as itself, several as a zip. */
export const exportUrl = (eventId: number, options: ExportOptions, pick: ExportPick) => {
	const query = new URLSearchParams(Object.entries(options).map(([key, on]) => [key, String(on)]));
	// An empty list stays `ids=`, never absent: absent means the whole event, and the server refuses empty.
	if ('ids' in pick) query.set('ids', pick.ids.join(','));
	else query.set('min_rating', String(pick.minRating));
	return `/api/events/${eventId}/export?${query}`;
};

/** One photo's single file, for handing to another app. */
export const fetchExport = (eventId: number, photoId: number, options: ExportOptions) =>
	exportApiEventsEventIdExportGet({
		path: { event_id: eventId },
		query: { ...options, ids: String(photoId) },
		parseAs: 'blob',
		throwOnError: true
	}) as unknown as Promise<Blob>;
