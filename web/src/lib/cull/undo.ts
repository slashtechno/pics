import type { Decision, PhotoOut } from './api';

/** The three things a cull action edits on a photo. */
export type State = { decision: Decision; rating: number; shared: boolean };
export type Snapshot = Map<number, State>;

export const snapshotOf = (photos: PhotoOut[]): Snapshot =>
	new Map(photos.map((p) => [p.id, { decision: p.decision, rating: p.rating, shared: p.shared }]));

/** One request's worth of undoing: these photos all need the same fields put back. */
export type Restore = { ids: number[]; patch: Partial<State> };

/**
 * What puts `photos` back to `before`, as the fewest requests: photos needing the same change travel
 * together (bulk updates can't carry a rating, so those stay single anyway). The decision and rating go
 * first and `shared` after, because the server refuses to share a rejected photo.
 */
export function restoreSteps(before: Snapshot, photos: PhotoOut[]): Restore[] {
	const groups = new Map<string, Restore>();
	const add = (id: number, patch: Partial<State>) => {
		if (!Object.keys(patch).length) return;
		const key = JSON.stringify(patch);
		const group = groups.get(key) ?? { ids: [], patch };
		group.ids.push(id);
		groups.set(key, group);
	};
	for (const p of photos) {
		const was = before.get(p.id);
		if (!was) continue;
		const first: Partial<State> = {};
		if (p.decision !== was.decision) first.decision = was.decision;
		if (p.rating !== was.rating) first.rating = was.rating;
		add(p.id, first);
	}
	for (const p of photos) {
		const was = before.get(p.id);
		if (was && p.shared !== was.shared) add(p.id, { shared: was.shared });
	}
	// Groups were created decision/rating first, then shared: Map keeps insertion order.
	return [...groups.values()];
}

export type UndoEntry = { label: string; before: Snapshot };

/** The cull screen's undo stack: newest on top, oldest forgotten past `limit`. */
export class UndoStack {
	private entries: UndoEntry[] = [];
	constructor(private limit = 50) {}

	push(entry: UndoEntry) {
		this.entries.push(entry);
		if (this.entries.length > this.limit) this.entries.shift();
	}

	clear() {
		this.entries = [];
	}

	pop(): UndoEntry | undefined {
		return this.entries.pop();
	}
}
