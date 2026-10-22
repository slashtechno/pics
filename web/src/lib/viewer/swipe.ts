/** Which way a finger swipe went: -1 back, 1 forward, 0 not a swipe (too short, too slow, or more vertical than sideways). */
export function swipeDirection(dx: number, dy: number, ms: number): -1 | 0 | 1 {
	if (ms > 800 || Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy) * 1.5) return 0;
	return dx < 0 ? 1 : -1; // dragging left reveals the next photo
}

/** Touch swipe on an element: calls `onswipe(1)` for next and `onswipe(-1)` for previous. Mouse and pen are left alone (they have arrows and keys). */
export function swipe(node: HTMLElement, options: { onswipe: (direction: -1 | 1) => void; disabled?: boolean }) {
	let opts = options;
	// Let the browser leave horizontal drags to us (it would otherwise claim them and cancel the pointer), but not while panning a zoomed photo.
	const allow = () => (node.style.touchAction = opts.disabled ? '' : 'pan-y');
	allow();
	let start: { x: number; y: number; t: number } | null = null;
	const down = (e: PointerEvent) => {
		// A second finger is a pinch, not a swipe.
		start = e.pointerType === 'touch' && !opts.disabled && !start ? { x: e.clientX, y: e.clientY, t: e.timeStamp } : null;
	};
	const up = (e: PointerEvent) => {
		if (!start) return;
		const direction = swipeDirection(e.clientX - start.x, e.clientY - start.y, e.timeStamp - start.t);
		start = null;
		if (direction) opts.onswipe(direction);
	};
	const cancel = () => (start = null);
	node.addEventListener('pointerdown', down);
	node.addEventListener('pointerup', up);
	node.addEventListener('pointercancel', cancel);
	return {
		update(next: typeof options) {
			opts = next;
			allow();
		},
		destroy() {
			node.removeEventListener('pointerdown', down);
			node.removeEventListener('pointerup', up);
			node.removeEventListener('pointercancel', cancel);
			node.style.touchAction = '';
		}
	};
}
