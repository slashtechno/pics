import type { OperationOut } from '$lib/api/hub/types.gen';
import { plural } from '$lib/format';

export type { OperationOut };
export type Kind = OperationOut['kind'];

/** Whether `op` is the `kind` of operation, on `eventId` when one is given. */
export const isOp = (op: OperationOut | null, kind: Kind, eventId?: number): op is OperationOut =>
	!!op && op.kind === kind && (eventId === undefined || op.event_id === eventId);

const RUNNING: Record<Kind, string> = {
	apply: 'Applying your decisions',
	empty_trash: 'Emptying the trash',
	delete_event: 'Deleting the gallery',
	restore_event: 'Restoring the gallery'
};

export const progressLabel = (op: OperationOut) => RUNNING[op.kind];

/** What a finished operation did, in words, and whether it needs the owner's attention. */
export function outcome(op: OperationOut): { tone: 'success' | 'warn' | 'error'; text: string } {
	if (op.failure) return { tone: 'error', text: `${RUNNING[op.kind]} stopped early: ${op.failure}. Run it again to carry on.` };
	const c = op.counts;
	const done = {
		apply: [c.trashed && `Moved ${plural(c.trashed, 'file')} to the trash.`, c.restored && `Restored ${plural(c.restored, 'file')}.`],
		empty_trash: [`Deleted ${plural(c.deleted ?? 0, 'file')} for good.`],
		delete_event: [c.left ? `${plural(c.left, 'file')} couldn't be moved; the gallery stays, try again.` : 'Gallery deleted. Its files wait in the trash until the trash empties.'],
		restore_event: [c.restored ? `Restored ${plural(c.restored, 'file')}.` : 'Gallery restored.']
	}[op.kind];
	const text = done.filter(Boolean).join(' ') || 'Nothing changed.';
	return { tone: op.errors.length || c.left ? 'warn' : 'success', text };
}
