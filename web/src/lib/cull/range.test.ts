import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { buildEntries } from './entries';
import { idsInRange, rangeBounds } from './range';

const p = (id: number, burst_id: number | null = null) => ({ id, burst_id, burst_best: false }) as unknown as PhotoOut;

describe('rangeBounds', () => {
	const order = [10, 20, 30, 40, 50];
	test('runs from the anchor to the clicked tile, whichever is first', () => {
		expect(rangeBounds(order, 20, 40)).toEqual([1, 3]);
		expect(rangeBounds(order, 40, 20)).toEqual([1, 3]);
	});
	test('a shift-click on the anchor itself is a range of one', () => {
		expect(rangeBounds(order, 30, 30)).toEqual([2, 2]);
	});
	test('a shift-click that crosses back over the anchor flips sides', () => {
		expect(rangeBounds(order, 30, 50)).toEqual([2, 4]);
		expect(rangeBounds(order, 30, 10)).toEqual([0, 2]);
	});
	test('no anchor, or an end that is off screen, has no range', () => {
		expect(rangeBounds(order, null, 20)).toBeNull();
		expect(rangeBounds(order, 99, 20)).toBeNull();
		expect(rangeBounds(order, 20, 99)).toBeNull();
	});
});

describe('idsInRange', () => {
	test('a collapsed burst in the range brings all its frames', () => {
		const entries = buildEntries([p(1), p(2, 7), p(3, 7), p(4)], new Set());
		expect(idsInRange(entries, 0, 2)).toEqual([1, 2, 3, 4]);
		expect(idsInRange(entries, 1, 1)).toEqual([2, 3]);
	});
	test('an expanded burst counts one tile per frame', () => {
		const entries = buildEntries([p(1), p(2, 7), p(3, 7), p(4)], new Set([7]));
		expect(idsInRange(entries, 1, 1)).toEqual([2]);
	});
});
