import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { buildEntries, entryPhoto, groupExpanded } from './entries';

const p = (id: number, burst_id: number | null = null, burst_best = false) =>
	({ id, burst_id, burst_best }) as unknown as PhotoOut;

describe('buildEntries', () => {
	test('lone photos and one-frame bursts stay plain photos', () => {
		const entries = buildEntries([p(1), p(2, 7)], new Set());
		expect(entries.map((e) => e.kind)).toEqual(['photo', 'photo']);
	});

	test('a collapsed burst is one entry led by its best frame', () => {
		const entries = buildEntries([p(1, 5), p(2, 5, true), p(3, 5)], new Set());
		expect(entries).toHaveLength(1);
		expect(entries[0].kind).toBe('burst');
		expect(entryPhoto(entries[0]).id).toBe(2);
	});

	test('an expanded burst is one frame entry per photo, numbered', () => {
		const entries = buildEntries([p(1, 5), p(2, 5)], new Set([5]));
		expect(entries.map((e) => e.kind)).toEqual(['frame', 'frame']);
		expect(entries[1]).toMatchObject({ index: 1, count: 2 });
	});
});

describe('groupExpanded', () => {
	test('consecutive frames of one burst become one group; neighbours stay loose', () => {
		const entries = buildEntries([p(1), p(2, 5), p(3, 5), p(4)], new Set([5]));
		const sections = groupExpanded(entries);
		expect(sections.map((s) => s.kind)).toEqual(['photo', 'group', 'photo']);
		expect(sections[1]).toMatchObject({ burstId: 5 });
	});
});
