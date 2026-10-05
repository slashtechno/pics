import { SvelteSet } from 'svelte/reactivity';
import { entryPhoto, type Entry } from './entries';
import type { PhotoOut } from './api';

/** What the selection reads from the cull screen; getters, so it always sees the current values. */
export type SelectionView = {
	photos: () => PhotoOut[];
	entries: () => Entry[];
	order: () => number[];
	cursor: () => number | null;
};

/** The hand-picked set of photos (pick mode, cmd-click, shift ranges). It only changes the set. */
export class Selection {
	private view!: SelectionView;
	anchor = $state<number | null>(null); // last plain click: where a shift-click range grows from
	picking = $state(false);
	ids = new SvelteSet<number>(); // photo ids picked by hand, while `picking` is on
	photos = $derived(this.view.photos().filter((p) => this.ids.has(p.id)));

	constructor(view: SelectionView) {
		this.view = view;
	}

	start() {
		this.picking = true;
		const here = this.view.entries().find((e) => entryPhoto(e).id === this.view.cursor());
		if (here) for (const p of photosOf(here)) this.ids.add(p.id);
		this.anchor = this.view.cursor();
	}

	/** A click on a tile, in the sense the tile has: in pick mode or with cmd/ctrl it takes the whole
	 *  thing the tile stands for, so a collapsed burst brings all its frames — the same set a shift
	 *  range or the decision keys act on. Already all in? All out. */
	pickEntry(entry: Entry) {
		this.picking = true;
		const photos = photosOf(entry);
		const all = photos.every((p) => this.ids.has(p.id));
		for (const p of photos) {
			if (all) this.ids.delete(p.id);
			else this.ids.add(p.id);
		}
		this.anchor = entryPhoto(entry).id;
	}

	/** Shift-click: everything between the anchor and `id` in the order on screen, added to the set. */
	extendTo(id: number) {
		const order = this.view.order();
		const a = this.anchor === null ? -1 : order.indexOf(this.anchor);
		const b = order.indexOf(id);
		if (a < 0 || b < 0) {
			// One end is off screen (the filter changed under us): take the tile we were given.
			this.picking = true;
			this.ids.add(id);
			this.anchor = id;
			return;
		}
		this.picking = true;
		this.addRange(Math.min(a, b), Math.max(a, b));
	}

	selectAllVisible() {
		this.picking = true;
		this.addRange(0, this.view.entries().length - 1);
	}

	stop() {
		this.picking = false;
		this.ids.clear();
		this.anchor = null;
	}

	/** Entries and cursor positions are the same list, so photo positions index entries directly. */
	private addRange(from: number, to: number) {
		for (const entry of this.view.entries().slice(from, to + 1))
			for (const photo of photosOf(entry)) this.ids.add(photo.id);
	}
}

/** What an entry stands for: a collapsed burst is all its frames, so a decision applies to the burst
 *  rather than to one frame of it. */
function photosOf(entry: Entry): PhotoOut[] {
	return entry.kind === 'burst' ? entry.frames : [entryPhoto(entry)];
}
