import { SvelteMap } from 'svelte/reactivity';
import { notify } from '$lib/toast';
import { plural } from '$lib/format';
import type { PhotoOut } from './api';
import { canShare } from './labels';

/** What staging reads from and does through the cull screen. */
export type StagingHost = {
	photos: () => PhotoOut[];
	current: () => PhotoOut | null;
	/** The hand-picked photos, or null when no set is being picked (then the cursor photo is the target). */
	picked: () => PhotoOut[] | null;
	share: (targets: PhotoOut[], shared: boolean) => Promise<boolean>;
	/** Run several changes as one undoable step. */
	asOneStep: (label: string, photos: PhotoOut[], run: () => Promise<void>) => Promise<void>;
};

const CANT_SHARE = "Rejected photos and photos in the trash can't be shared";

/** Sharing is staged, never applied by a stray key: the bar applies it on purpose (A). */
export class Staging {
	changes = new SvelteMap<number, boolean>(); // photo id -> target shared value

	constructor(private host: StagingHost) {}

	toggle() {
		const picked = this.host.picked();
		if (!picked) {
			// One photo toggles itself, and pressing again puts it back.
			const p = this.host.current();
			if (!p) return;
			if (!canShare(p)) return notify('error', CANT_SHARE);
			const next = this.changes.get(p.id) ?? !p.shared;
			if (next === p.shared) this.changes.delete(p.id);
			else this.changes.set(p.id, next);
			return;
		}
		if (!picked.length) return; // picking with nothing picked: there is no target, and the cursor is not one
		const allowed = picked.filter(canShare);
		if (!allowed.length) return notify('error', CANT_SHARE);
		if (allowed.length < picked.length)
			notify('info', `${plural(picked.length - allowed.length, 'photo')} that can't be shared left alone`);
		// A set gets one instruction, not a per-photo flip: toggling each one on its own would unshare
		// half of a mixed pick without you asking. The bar above says which way it is going.
		const share = !allowed.every((p) => p.shared);
		for (const p of allowed) {
			if (share === p.shared) this.changes.delete(p.id);
			else this.changes.set(p.id, share);
		}
	}

	/** Stage a share/unshare for these photos (the "Share N kept" button); rejected ones are skipped. */
	stage(photos: PhotoOut[], shared: boolean) {
		for (const p of photos.filter(canShare)) {
			if (p.shared === shared) this.changes.delete(p.id);
			else this.changes.set(p.id, shared);
		}
	}

	/** Staged changes put back after a reload. */
	restore(changes: [number, boolean][]) {
		for (const [id, shared] of changes) this.changes.set(id, shared);
	}

	discard() {
		this.changes.clear();
	}

	async apply() {
		const staged = [...this.changes];
		this.changes.clear();
		const all = staged.map(([id]) => this.host.photos().find((p) => p.id === id)).filter((p): p is PhotoOut => Boolean(p));
		await this.host.asOneStep('Sharing changes', all, async () => {
			for (const value of [true, false]) {
				const targets = all.filter((p) => staged.some(([id, v]) => id === p.id && v === value));
				// A failed request puts its photos back in the staged set, so a retry has them.
				if (!(await this.host.share(targets, value))) for (const p of targets) this.changes.set(p.id, value);
			}
		});
	}
}
