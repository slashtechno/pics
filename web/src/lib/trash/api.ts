import '$lib/api/client';
import { emptyTrashApiTrashEmptyPost, trashSummaryApiTrashGet } from '$lib/api/hub/sdk.gen';
import type { TrashOut } from '$lib/api/hub/types.gen';

export type { TrashOut };

export const trashSummary = () => trashSummaryApiTrashGet({ throwOnError: true });
/** `fileCount` is what the owner saw; the server refuses (409) if the trash changed since. */
export const emptyTrash = (fileCount: number) =>
	emptyTrashApiTrashEmptyPost({ body: { file_count: fileCount }, throwOnError: true });
