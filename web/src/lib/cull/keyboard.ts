import { findBinding, shouldIgnoreKey, type Binding } from '$lib/keys';
import type { Cull } from './cull.svelte';
import type { Decision } from './api';
import { DECISIONS } from './labels';

type Where = 'grid' | 'loupe';
export type Ctx = { cull: Cull; showHelp: () => void };

/** The letters a button also shows, so a key and its hint can't differ. (Decisions' letters are in `DECISIONS`.) */
export const KEY = { keepOnly: 'K', stage: 'S', saveSharing: 'A', cover: 'C', zoom: 'Z', singleFrame: 'F', help: '?' } as const;

const decisions: Binding<Ctx, Where>[] = (Object.keys(DECISIONS) as Decision[]).map((d) => ({
	keys: [DECISIONS[d].key],
	label: DECISIONS[d].key,
	help: `${DECISIONS[d].label}. ${DECISIONS[d].explain}`,
	run: ({ cull }) => cull.decide(d)
}));

/**
 * Every cull-screen shortcut, once. `handleKey` runs the first match, the help dialog lists the rows
 * (bindings sharing a `label` are one row), and keyboard.test.ts fails if two claim the same key.
 */
export const BINDINGS: Binding<Ctx, Where>[] = [
	{ keys: ['ArrowLeft'], repeat: true, label: '← →', help: 'Previous / next photo (in the loupe: every frame of every burst)', run: ({ cull }) => cull.move(-1) },
	{ keys: ['ArrowRight'], repeat: true, label: '← →', help: '', run: ({ cull }) => cull.move(1) },
	{ keys: ['ArrowUp'], repeat: true, label: '↑ ↓', help: 'Row up / down (in the loupe: previous / next burst)', run: ({ cull }) => cull.moveRow(-1) },
	{ keys: ['ArrowDown'], repeat: true, label: '↑ ↓', help: '', run: ({ cull }) => cull.moveRow(1) },
	{
		keys: ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'],
		mods: ['shift'],
		where: 'grid',
		repeat: true,
		label: 'Shift + arrows',
		help: 'Extend the picked set from the anchor',
		run: ({ cull }, e) =>
			cull.extendSelection(() => (e.key === 'ArrowUp' || e.key === 'ArrowDown' ? cull.moveRow(e.key === 'ArrowUp' ? -1 : 1) : cull.move(e.key === 'ArrowLeft' ? -1 : 1)))
	},
	{ keys: ['a'], mods: ['mod'], label: '⌘ A', help: 'Pick everything on screen', run: ({ cull }) => cull.selectAllVisible() },
	{ keys: ['z'], mods: ['mod'], label: '⌘ Z', help: 'Undo the last decision, rating or share change', run: ({ cull }) => void cull.undo() },
	{ keys: ['p'], where: 'grid', label: 'P', help: 'Pick or unpick the photo under the cursor', run: ({ cull }) => cull.togglePickCursor() },
	{ keys: ['Enter'], label: 'Enter', help: 'Open the loupe (on a collapsed burst: expand it)', run: ({ cull }) => cull.activate() },
	{ keys: [' '], label: 'Space', help: 'Expand or collapse the burst under the cursor', run: ({ cull }) => cull.toggleBurstOfCurrent() },
	{ keys: ['Escape'], label: 'Esc', help: 'Step back: zoom, then a burst’s single frame, then the loupe, then picking, then an expanded burst', run: ({ cull }) => cull.back() },
	...decisions,
	{ keys: [KEY.keepOnly], label: KEY.keepOnly, help: 'Keep this frame (every file), reject the rest of its burst', run: ({ cull }) => cull.keepOnlyThis() },
	{ keys: ['0', '1', '2', '3', '4', '5'], label: '0–5', help: 'Star rating (0 clears)', run: ({ cull }, e) => cull.rate(Number(e.key)) },
	{ keys: [KEY.stage], label: KEY.stage, help: 'Stage a share change for what you picked (nothing happens until you apply)', run: ({ cull }) => cull.stageShare() },
	{ keys: [KEY.saveSharing], label: KEY.saveSharing, help: 'Save the staged share changes', run: ({ cull }) => cull.applySharing() },
	{ keys: [KEY.cover], label: KEY.cover, help: 'Make this photo the event’s cover (on the cover already: back to the event’s own choice)', run: ({ cull }) => cull.toggleCover() },
	{ keys: ['e'], label: 'E', help: 'Download this photo full-res', run: ({ cull }) => cull.exportCurrent() },
	{ keys: [KEY.zoom], label: KEY.zoom, help: 'Zoom to 100% (loads the original JPEG); pinch, Ctrl + scroll or double-click zoom too, then drag or scroll to pan', run: ({ cull }) => cull.toggleZoom() },
	{ keys: [KEY.singleFrame], where: 'loupe', label: KEY.singleFrame, help: 'Fit one frame to the screen instead of the burst side by side; again to go back. Zoomed in: fit to screen', run: ({ cull }) => cull.toggleSingleFrame() },
	{ keys: [KEY.help], label: KEY.help, help: 'This help', run: ({ showHelp }) => showHelp() }
];

// bits-ui marks the content of every open dialog, sheet, menu and select. (The loupe is not one of them.)
const OVERLAY_OPEN = '[data-slot$="-content"][data-state="open"]';

export function handleKey(e: KeyboardEvent, cull: Cull, showHelp: () => void) {
	if (shouldIgnoreKey(e) || document.querySelector(OVERLAY_OPEN)) return;
	const binding = findBinding(BINDINGS, e, cull.loupe ? 'loupe' : 'grid');
	if (!binding) return;
	e.preventDefault();
	if (e.repeat && !binding.repeat) return;
	binding.run({ cull, showHelp }, e);
}
