import type { Cull } from './cull.svelte';

/** Shown in the shortcuts dialog. Keep in step with `handleKey` below. */
export const SHORTCUTS: [string, string][] = [
	['← →', 'Previous / next photo'],
	['↑ ↓', 'Row up / down (in the loupe: previous / next burst)'],
	['Enter', 'Open the loupe (on a collapsed burst: expand it)'],
	['Space', 'Expand or collapse the burst under the cursor'],
	['Esc', 'Close the loupe or zoom; collapse a burst; leave select mode'],
	['B', 'Keep both (JPEG and RAW)'],
	['J', 'JPEG only (the RAW goes to trash on apply)'],
	['R', 'RAW only (the JPEG goes to trash on apply)'],
	['X', 'Reject (both go to trash on apply)'],
	['U', 'Undecided'],
	['K', 'Keep this frame (both files), reject the rest of its burst'],
	['0–5', 'Star rating (0 clears)'],
	['S', 'Stage a share change (nothing happens until you apply)'],
	['A', 'Apply the staged share changes'],
	['E', 'Download this photo full-res (Google-Photos target)'],
	['Z', 'Zoom to 100% (loads the original JPEG)'],
	['?', 'This help']
];

// bits-ui marks the content of every open dialog, sheet, menu and select. (The loupe is not one of them.)
const OVERLAY_OPEN = '[data-slot$="-content"][data-state="open"]';

const isTyping = (t: EventTarget | null) =>
	t instanceof HTMLElement && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName));

export function handleKey(e: KeyboardEvent, cull: Cull, showHelp: () => void) {
	if (e.metaKey || e.ctrlKey || e.altKey || isTyping(e.target) || document.querySelector(OVERLAY_OPEN)) return;
	const burstEntry = cull.entries.find((en) => en.kind === 'burst' && en.cover.id === cull.cursor);
	const actions: Record<string, () => void> = {
		ArrowLeft: () => cull.move(-1),
		ArrowRight: () => cull.move(1),
		ArrowUp: () => cull.moveRow(-1),
		ArrowDown: () => cull.moveRow(1),
		Enter: () => {
			if (burstEntry?.kind === 'burst' && !cull.loupe) cull.toggleBurst(burstEntry.burstId);
			else cull.loupe = true;
		},
		' ': () => cull.toggleBurstOfCurrent(),
		Escape: () => {
			if (cull.picking) cull.stopPicking();
			else if (cull.zoom) cull.zoom = false;
			else if (cull.loupe) cull.loupe = false;
			else if (cull.current?.burst_id != null && cull.expanded.has(cull.current.burst_id))
				cull.toggleBurst(cull.current.burst_id);
		},
		b: () => cull.decide('keep_both'),
		j: () => cull.decide('keep_jpeg'),
		r: () => cull.decide('keep_raw'),
		x: () => cull.decide('reject'),
		u: () => cull.decide('undecided'),
		k: () => cull.keepOnlyThis(),
		s: () => cull.stageShare(),
		a: () => cull.applySharing(),
		e: () => cull.exportCurrent(),
		z: () => (cull.loupe ? (cull.zoom = !cull.zoom) : ((cull.loupe = true), (cull.zoom = true))),
		'?': showHelp
	};
	const action = /^[0-5]$/.test(e.key) ? () => cull.rate(Number(e.key)) : actions[e.key.length === 1 ? e.key.toLowerCase() : e.key];
	if (action) {
		e.preventDefault();
		action();
	}
}
