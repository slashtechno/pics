import { photosOf, type Entry } from './entries';

/**
 * The two ends (low, high) of a shift-range between the anchor and `id` in the order on screen, or null when
 * either is not on screen (a filter changed under the anchor), so the caller can fall back to the one tile.
 */
export function rangeBounds(order: number[], anchor: number | null, id: number): [number, number] | null {
	const a = anchor === null ? -1 : order.indexOf(anchor);
	const b = order.indexOf(id);
	return a < 0 || b < 0 ? null : [Math.min(a, b), Math.max(a, b)];
}

/** Every photo id the entries from `from` to `to` (inclusive) stand for; a collapsed burst brings all its frames. */
export function idsInRange(entries: Entry[], from: number, to: number): number[] {
	return entries.slice(from, to + 1).flatMap((e) => photosOf(e).map((p) => p.id));
}
