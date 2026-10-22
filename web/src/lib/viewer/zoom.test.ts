import { expect, test } from 'bun:test';
import { fullScale, wheelIntent } from './zoom';

test('100% is the reciprocal of how far the fit shrank the photo; a small photo stays at fit', () => {
	expect(fullScale({ w: 6000, h: 4000 }, { w: 1500, h: 1000 })).toBe(4);
	expect(fullScale({ w: 4000, h: 6000 }, { w: 1500, h: 1000 })).toBe(6); // portrait: the height decides
	expect(fullScale({ w: 800, h: 600 }, { w: 1500, h: 1000 })).toBe(1);
});

const wheel = (deltaX: number, deltaY: number, ctrlKey = false, deltaMode = 0) => ({ ctrlKey, deltaX, deltaY, deltaMode });

const zoomTo = (e: ReturnType<typeof wheel>, scale: number) => (wheelIntent(e, scale) as { zoomTo: number }).zoomTo;

test('a pinch (ctrl + wheel) zooms about the pointer: spreading zooms in, pinching zooms out', () => {
	expect(zoomTo(wheel(0, -10, true), 2) > 2).toBe(true);
	expect(zoomTo(wheel(0, 10, true), 2) < 2).toBe(true);
});

test('one huge ctrl + wheel notch cannot jump the zoom', () => {
	expect(zoomTo(wheel(0, -1000, true), 1) < 1.5).toBe(true);
});

test('a plain scroll pans the other way and never zooms; zoomed in, it moves the photo less on screen than the finger', () => {
	expect(wheelIntent(wheel(10, 20), 1)).toEqual({ panBy: { x: -10, y: -20 } });
	expect(wheelIntent(wheel(10, 20), 2)).toEqual({ panBy: { x: -5, y: -10 } });
});
