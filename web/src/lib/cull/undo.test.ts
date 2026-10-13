import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { restoreSteps, snapshotOf, UndoStack } from './undo';

const p = (id: number, decision = 'undecided', rating = 0, shared = false) =>
	({ id, decision, rating, shared }) as unknown as PhotoOut;

describe('restoreSteps', () => {
	test('photos needing the same change go in one request', () => {
		const before = snapshotOf([p(1), p(2), p(3, 'keep_both')]);
		const now = [p(1, 'reject'), p(2, 'reject'), p(3, 'reject')];
		const steps = restoreSteps(before, now);
		expect(steps).toEqual([
			{ ids: [1, 2], patch: { decision: 'undecided' } },
			{ ids: [3], patch: { decision: 'keep_both' } }
		]);
	});
	test('unrejecting comes before re-sharing, since a rejected photo cannot be shared', () => {
		const before = snapshotOf([p(1, 'keep_both', 0, true)]);
		const steps = restoreSteps(before, [p(1, 'reject', 0, false)]);
		expect(steps.map((s) => Object.keys(s.patch)[0])).toEqual(['decision', 'shared']);
	});
	test('a photo that is already as it was needs nothing', () => {
		expect(restoreSteps(snapshotOf([p(1)]), [p(1)])).toEqual([]);
	});
});

describe('UndoStack', () => {
	test('pops newest first and forgets the oldest past its limit', () => {
		const s = new UndoStack(2);
		for (const label of ['a', 'b', 'c']) s.push({ label, before: new Map() });
		expect(s.pop()?.label).toBe('c');
		expect(s.pop()?.label).toBe('b');
		expect(s.pop()).toBe(undefined);
	});
});
