import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { parseResume, reconcile, type Resume } from './resume';

const photo = (id: number, extra: Partial<PhotoOut> = {}) => ({ id, decision: 'undecided', shared: false, burst_id: null, files: [{ kind: 'jpeg', state: 'present' }], ...extra }) as PhotoOut;
const saved = (extra: Partial<Resume> = {}): Resume => ({
	folder: '/photos/e',
	filters: [],
	sort: null,
	cursor: 2,
	loupe: false,
	expanded: [],
	picked: null,
	staged: [],
	...extra
});

describe('parseResume', () => {
	test('takes what was written, and drops filters that no longer exist', () => {
		const r = parseResume({ ...saved({ filters: ['reject'] }), filters: ['reject', 'gone-filter'] });
		expect(r?.filters).toEqual(['reject']);
	});

	test('anything else is no memory', () => {
		for (const bad of [null, 'x', 7, {}, { ...saved(), cursor: 'a' }, { ...saved(), folder: 3 }, { ...saved(), staged: [[1, 'yes']] }, { ...saved(), sort: 'newest' }])
			expect(parseResume(bad)).toBeNull();
	});
});

describe('reconcile', () => {
	test('forgets photos and bursts that are gone', () => {
		const r = reconcile(saved({ cursor: 9, expanded: [1, 5], picked: [1, 9] }), [photo(1, { burst_id: 1 }), photo(2)]);
		expect(r.cursor).toBeNull();
		expect(r.expanded).toEqual([1]);
		expect(r.picked).toEqual([1]);
	});

	test('the loupe only comes back on a photo that exists, and never over a picked set', () => {
		const photos = [photo(1), photo(2)];
		expect(reconcile(saved({ loupe: true }), photos).loupe).toBe(true);
		expect(reconcile(saved({ loupe: true, cursor: 9 }), photos).loupe).toBe(false);
		expect(reconcile(saved({ loupe: true, picked: [1] }), photos).loupe).toBe(false);
	});

	test('a staged share survives only if it would still change something on a photo that can be shared', () => {
		const photos = [photo(1), photo(2, { shared: true }), photo(3, { decision: 'reject' }), photo(4), photo(5, { files: [{ kind: 'jpeg', state: 'trashed' }] as PhotoOut['files'] })];
		const r = reconcile(saved({ staged: [[1, true], [2, true], [3, true], [4, false], [5, true], [9, true]] }), photos);
		expect(r.staged).toEqual([[1, true]]);
	});
});
