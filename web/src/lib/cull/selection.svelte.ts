import { SvelteSet } from 'svelte/reactivity';
import { entryPhoto, photosOf, type Entry } from './entries';
import { idsInRange, rangeBounds } from './range';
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
	/** What was picked before the current range began: Shift+click or Shift+arrows re-draw the range on top of it, so Shift+← can shrink what Shift+→ grew. */
	private base = new Set<number>();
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
		this.setAnchor(this.view.cursor());
	}

	/** A new plain starting point for ranges: whatever is picked now stays picked under them. */
	setAnchor(id: number | null) {
		this.anchor = id;
		this.base = new Set(this.ids);
	}

	/** For Shift+arrow: moving the cursor resets the anchor (a plain move), which a range being extended must survive. */
	keepRange() {
		const { anchor, base } = this;
		return () => {
			this.anchor = anchor;
			this.base = base;
		};
	}

	/** Pick or unpick a tile, in the sense the tile has (a click, and the P key): in pick mode or with
	 *  cmd/ctrl it takes the whole thing the tile stands for, so a collapsed burst brings all its frames —
	 *  the same set a shift range or the decision keys act on. Already all in? All out. */
	pickEntry(entry: Entry) {
		this.picking = true;
		const photos = photosOf(entry);
		const all = photos.every((p) => this.ids.has(p.id));
		for (const p of photos) {
			if (all) this.ids.delete(p.id);
			else this.ids.add(p.id);
		}
		this.setAnchor(entryPhoto(entry).id);
	}

	/** Shift-click or Shift+arrows: what was picked before the range began, plus everything between the anchor and `id` in the order on screen. */
	extendTo(id: number) {
		this.picking = true;
		const bounds = rangeBounds(this.view.order(), this.anchor, id);
		if (!bounds) {
			// One end is off screen (the filter changed under us): take the tile we were given.
			this.ids.add(id);
			this.setAnchor(id);
			return;
		}
		this.ids.clear();
		for (const keep of this.base) this.ids.add(keep);
		this.addRange(...bounds);
	}

	selectAllVisible() {
		this.picking = true;
		this.addRange(0, this.view.entries().length - 1);
		this.base = new Set(this.ids);
	}

	/** Drop picked photos that are no longer on screen (a filter hid them, a decision moved them out), so
	 *  the bar's count and the keys' targets only ever mean what you can see. */
	keepOnly(visible: PhotoOut[]) {
		const shown = new Set(visible.map((p) => p.id));
		for (const id of [...this.ids]) if (!shown.has(id)) this.ids.delete(id);
		for (const id of [...this.base]) if (!shown.has(id)) this.base.delete(id);
	}

	/** Pick mode with this set already in it (a reloaded tab). */
	restore(ids: number[]) {
		this.picking = true;
		for (const id of ids) this.ids.add(id);
		this.setAnchor(this.view.cursor());
	}

	stop() {
		this.picking = false;
		this.ids.clear();
		this.anchor = null;
		this.base = new Set();
	}

	/** Entries and cursor positions are the same list, so photo positions index entries directly. */
	private addRange(from: number, to: number) {
		for (const id of idsInRange(this.view.entries(), from, to)) this.ids.add(id);
	}
}
