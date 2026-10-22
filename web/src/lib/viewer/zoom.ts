/** Past this scale a photo counts as zoomed in (Panzoom's own float math rarely lands on exactly 1). */
export const ZOOM_EPSILON = 0.01;

/**
 * The scale at which one image pixel is one screen pixel. At scale 1 the photo is fitted to its box
 * (`object-contain`), so 100% is the reciprocal of how much that fit shrank it; a photo smaller than
 * its box is already past 100% and stays at 1.
 */
export function fullScale(natural: { w: number; h: number }, box: { w: number; h: number }): number {
	const fit = Math.min(box.w / natural.w, box.h / natural.h);
	return fit > 0 && fit < 1 ? 1 / fit : 1;
}

const LINE_PX = 16;
const MAX_PINCH_DELTA = 30;
const PINCH_SPEED = 0.01;

export type WheelIntent = { zoomTo: number } | { panBy: { x: number; y: number } };

/**
 * What one wheel event means. A trackpad pinch (and Ctrl + wheel) arrives as a wheel event with
 * `ctrlKey`: that zooms. Everything else is a two-finger scroll or a wheel turn: that pans, so
 * scrolling never changes the zoom. `panBy` is in Panzoom's units (screen pixels / scale, sign flipped).
 */
export function wheelIntent(e: { ctrlKey: boolean; deltaX: number; deltaY: number; deltaMode: number }, scale: number): WheelIntent {
	const unit = e.deltaMode === 1 ? LINE_PX : 1;
	if (e.ctrlKey) {
		const d = Math.max(-MAX_PINCH_DELTA, Math.min(MAX_PINCH_DELTA, e.deltaY * unit));
		return { zoomTo: scale * Math.exp(-d * PINCH_SPEED) };
	}
	return { panBy: { x: (-e.deltaX * unit) / scale, y: (-e.deltaY * unit) / scale } };
}
