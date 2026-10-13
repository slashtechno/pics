import type { PhotoOut } from './api';

/** Which burst a photo belongs to for ↑/↓ in the loupe; a lone photo is its own group. */
const groupOf = (p: PhotoOut) => p.burst_id ?? `p${p.id}`;

/**
 * Where ←/→ lands from `cursor` in `ids`, `delta` photos along, stopping at the ends. A cursor that is
 * not in the list (the loupe shows a frame the filter hides) steps to the nearest listed photo in that
 * direction by its place in `photos`, rather than jumping back to the start.
 */
export function step(ids: number[], photos: PhotoOut[], cursor: number | null, delta: number): number | null {
	if (!ids.length) return null;
	const clamp = (i: number) => ids[Math.max(0, Math.min(ids.length - 1, i))];
	if (cursor === null) return ids[0];
	const i = ids.indexOf(cursor);
	if (i >= 0) return clamp(i + delta);
	const listed = new Set(ids);
	const at = photos.findIndex((p) => p.id === cursor);
	if (at < 0) return ids[0];
	const hop = Math.sign(delta) || 1;
	for (let j = at + hop, left = Math.abs(delta) || 1; j >= 0 && j < photos.length; j += hop) {
		if (!listed.has(photos[j].id)) continue;
		if (--left === 0) return photos[j].id;
	}
	return ids[hop > 0 ? ids.length - 1 : 0];
}

/** ↑/↓ in the loupe: the first frame of the next (or previous) burst or lone photo in `ids`. */
export function stepGroup(ids: number[], photos: PhotoOut[], cursor: number | null, direction: 1 | -1): number | null {
	const byId = new Map(photos.map((p) => [p.id, p]));
	const key = (id: number) => groupOf(byId.get(id)!);
	const i = cursor === null ? -1 : ids.indexOf(cursor);
	if (i < 0) return step(ids, photos, cursor, direction);
	const here = key(ids[i]);
	let j = i + direction;
	while (j >= 0 && j < ids.length && key(ids[j]) === here) j += direction;
	if (j < 0 || j >= ids.length) return ids[i];
	// Heading up we land on the last frame of the group; walk back to its first.
	const target = key(ids[j]);
	while (direction < 0 && j > 0 && key(ids[j - 1]) === target) j--;
	return ids[j];
}
