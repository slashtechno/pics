import type { PhotoOut } from './api';

/** One tile in the grid: a lone photo, a collapsed burst, or one frame of an expanded burst. */
export type Entry =
	| { kind: 'photo'; photo: PhotoOut }
	| { kind: 'burst'; burstId: number; cover: PhotoOut; frames: PhotoOut[] }
	| { kind: 'frame'; photo: PhotoOut; burstId: number; index: number; count: number };

export function buildEntries(photos: PhotoOut[], expanded: Set<number>): Entry[] {
	const entries: Entry[] = [];
	for (let i = 0; i < photos.length; ) {
		const p = photos[i];
		if (p.burst_id === null) {
			entries.push({ kind: 'photo', photo: p });
			i++;
			continue;
		}
		const frames: PhotoOut[] = [];
		while (i < photos.length && photos[i].burst_id === p.burst_id) frames.push(photos[i++]);
		if (frames.length === 1) entries.push({ kind: 'photo', photo: frames[0] });
		else if (expanded.has(p.burst_id))
			frames.forEach((f, index) =>
				entries.push({ kind: 'frame', photo: f, burstId: p.burst_id!, index, count: frames.length })
			);
		else entries.push({ kind: 'burst', burstId: p.burst_id, cover: frames.find((f) => f.burst_best) ?? frames[0], frames });
	}
	return entries;
}

/** The photo the cursor lands on for each entry, in grid order. */
export const entryPhoto = (e: Entry) => (e.kind === 'burst' ? e.cover : e.photo);

/** What an entry stands for: a collapsed burst is all its frames, so a decision applies to the burst
 *  rather than to one frame of it. */
export const photosOf = (e: Entry): PhotoOut[] => (e.kind === 'burst' ? e.frames : [entryPhoto(e)]);

export type Section =
	| Entry
	| { kind: 'group'; burstId: number; frames: Extract<Entry, { kind: 'frame' }>[] };

/** Consecutive frame entries of one burst render as a single outlined group, not loose tiles. */
export function groupExpanded(entries: Entry[]): Section[] {
	const sections: Section[] = [];
	for (let i = 0; i < entries.length; ) {
		const e = entries[i];
		if (e.kind !== 'frame') {
			sections.push(e);
			i++;
			continue;
		}
		const frames: Extract<Entry, { kind: 'frame' }>[] = [];
		for (const f of entries.slice(i)) {
			if (f.kind !== 'frame' || f.burstId !== e.burstId) break;
			frames.push(f);
			i++;
		}
		sections.push({ kind: 'group', burstId: e.burstId, frames });
	}
	return sections;
}
