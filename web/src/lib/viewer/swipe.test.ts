import { expect, test } from 'bun:test';
import { swipeDirection } from './swipe';

test('a quick, mostly sideways drag is a swipe; dragging left goes forward', () => {
	expect(swipeDirection(-120, 10, 200)).toBe(1);
	expect(swipeDirection(120, -10, 200)).toBe(-1);
});

test('short, slow or mostly vertical drags are not swipes', () => {
	expect(swipeDirection(-30, 0, 100)).toBe(0);
	expect(swipeDirection(-200, 0, 1200)).toBe(0);
	expect(swipeDirection(-100, 90, 200)).toBe(0);
});
