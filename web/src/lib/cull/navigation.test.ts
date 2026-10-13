import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { step, stepGroup } from './navigation';

const p = (id: number, burst_id: number | null = null) => ({ id, burst_id }) as unknown as PhotoOut;
// 1 | burst 5: 2 3 4 | 6 | burst 7: 7 8
const photos = [p(1), p(2, 5), p(3, 5), p(4, 5), p(6), p(7, 7), p(8, 7)];
const ids = photos.map((x) => x.id);

describe('step', () => {
	test('reaches every frame of a burst and stops at the ends', () => {
		expect(step(ids, photos, 2, 1)).toBe(3);
		expect(step(ids, photos, 3, 1)).toBe(4);
		expect(step(ids, photos, 1, -1)).toBe(1);
		expect(step(ids, photos, 8, 1)).toBe(8);
	});
	test('a cursor the list does not hold steps to its nearest listed neighbour', () => {
		const shown = [1, 2, 4, 6, 7, 8]; // 3 filtered out
		expect(step(shown, photos, 3, 1)).toBe(4);
		expect(step(shown, photos, 3, -1)).toBe(2);
	});
});

describe('stepGroup', () => {
	test('jumps between bursts and lone photos', () => {
		expect(stepGroup(ids, photos, 1, 1)).toBe(2);
		expect(stepGroup(ids, photos, 3, 1)).toBe(6);
		expect(stepGroup(ids, photos, 6, -1)).toBe(2);
		expect(stepGroup(ids, photos, 7, -1)).toBe(6);
	});
	test('stays put at the first and last group', () => {
		expect(stepGroup(ids, photos, 1, -1)).toBe(1);
		expect(stepGroup(ids, photos, 8, 1)).toBe(8);
	});
});
