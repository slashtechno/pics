import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { applyFilters, exposureLabel, filesLabel, isVisibleToGuests, refusal, trashLabel } from './labels';

type FileState = 'present' | 'pending' | 'trashed' | 'deleted';

function photo(over: Partial<PhotoOut> = {}, files: [string, FileState][] = [['jpeg', 'present']]): PhotoOut {
	return {
		decision: 'undecided',
		shared: false,
		exposure: 'ok',
		files: files.map(([kind, state]) => ({ kind, state })),
		...over
	} as unknown as PhotoOut;
}

describe('exposureLabel', () => {
	test('names only the flagged exposures', () => {
		expect(exposureLabel(photo())).toBeNull();
		expect(exposureLabel(photo({ exposure: 'under' }))).toBe('Dark');
		expect(exposureLabel(photo({ exposure: 'over' }))).toBe('Bright');
	});
});

describe('trashLabel', () => {
	test('trashed files say In trash, an emptied trash says Deleted', () => {
		expect(trashLabel(photo())).toBeNull();
		expect(trashLabel(photo({}, [['jpeg', 'present'], ['raw', 'trashed']]))).toBe('In trash');
		expect(trashLabel(photo({}, [['jpeg', 'deleted'], ['raw', 'deleted']]))).toBe('Deleted');
	});

	test('a photo with no files is not Deleted', () => {
		expect(trashLabel(photo({}, []))).toBeNull();
	});
});

describe('isVisibleToGuests', () => {
	test('needs shared and not rejected', () => {
		expect(isVisibleToGuests(photo({ shared: true }))).toBe(true);
		expect(isVisibleToGuests(photo({ shared: true, decision: 'reject' }))).toBe(false);
		expect(isVisibleToGuests(photo({ shared: false }))).toBe(false);
	});
});

describe('refusal', () => {
	test('JPEG only needs a JPEG, RAW only needs a RAW', () => {
		const rawOnly = photo({}, [['raw', 'present']]);
		expect(refusal(rawOnly, 'keep_jpeg')).toContain('no JPEG');
		expect(refusal(rawOnly, 'keep_raw')).toBeNull();
		expect(refusal(photo(), 'keep_raw')).toContain('no RAW');
		expect(refusal(photo(), 'reject')).toBeNull();
	});
});

describe('filesLabel', () => {
	test('names the files the photo has', () => {
		expect(filesLabel(photo())).toBe('JPEG');
		expect(filesLabel(photo({}, [['raw', 'present']]))).toBe('RAW');
		expect(filesLabel(photo({}, [['jpeg', 'present'], ['raw', 'pending']]))).toBe('RAW + JPEG');
	});
	test('a trashed or purged file no longer counts', () => {
		expect(filesLabel(photo({}, [['jpeg', 'present'], ['raw', 'trashed']]))).toBe('JPEG');
		expect(filesLabel(photo({}, [['jpeg', 'deleted'], ['raw', 'trashed']]))).toBeNull();
	});
});

describe('applyFilters', () => {
	const both = photo({ id: 1, decision: 'keep_both' });
	const jpeg = photo({ id: 2, decision: 'keep_jpeg' });
	const raw = photo({ id: 3, decision: 'keep_raw' });
	const all = [both, jpeg, raw];
	const ids = (list: PhotoOut[]) => list.map((p) => p.id);

	test('no filter chosen shows everything', () => {
		expect(applyFilters(all, [])).toEqual(all);
	});
	test('one filter shows what passes it', () => {
		expect(ids(applyFilters(all, ['keep_jpeg']))).toEqual([2]);
	});
	test('several filters show photos that pass any of them, in the original order', () => {
		expect(ids(applyFilters(all, ['keep_jpeg', 'keep_both']))).toEqual([1, 2]);
	});
});
