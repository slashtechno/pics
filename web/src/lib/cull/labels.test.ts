import { describe, expect, test } from 'bun:test';
import type { PhotoOut } from './api';
import { applyFilters, choices, exposureLabel, leaveInTrashDecision, filesLabel, isVisibleToGuests, refusal, trashLabel } from './labels';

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
	test('a photo with a file in the trash says In trash', () => {
		expect(trashLabel(photo())).toBeNull();
		expect(trashLabel(photo({}, [['jpeg', 'present'], ['raw', 'trashed']]))).toBe('In trash');
	});

	test('a photo with no files says nothing', () => {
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

	test('a photo with nothing left on the NAS only takes Keep all (the restore) or Reject (taking it back)', () => {
		const inTrash = photo({}, [['jpeg', 'trashed'], ['raw', 'trashed']]);
		expect(refusal(inTrash, 'keep_both')).toBeNull();
		expect(refusal(inTrash, 'reject')).toBeNull();
		expect(refusal(inTrash, 'undecided')).toContain('Restore it first');
		expect(refusal(photo({}, [['jpeg', 'present'], ['raw', 'trashed']]), 'keep_jpeg')).toBeNull(); // a live photo can still undo JPEG only
	});
});

describe('choices', () => {
	const trashed = (decision: PhotoOut['decision'] = 'reject') => photo({ decision }, [['jpeg', 'trashed'], ['raw', 'deleted']]);

	test('photos all in the trash are offered Restore and Leave in trash, and nothing else', () => {
		const set = choices([trashed(), trashed()]);
		expect(set.map((c) => [c.label, c.decision, c.disabled])).toEqual([['Restore', 'keep_both', false], ['Leave in trash', 'reject', false]]);
		expect(choices([trashed('keep_both')])[0].pressed).toBe(true);
	});

	test('in a mixed set Restore counts only the photos in the trash, and a button is off only if every photo refuses it', () => {
		const set = choices([photo(), trashed(), trashed('keep_both')]);
		expect(set.map((c) => c.label).slice(-1)).toEqual(['Restore']); // one to restore: the other is already coming back
		expect(choices([photo(), trashed(), trashed()]).slice(-1)[0].label).toBe('Restore 2');
		expect(set.find((c) => c.id === 'keep_raw')?.disabled).toBe(true); // a JPEG-only photo and two in the trash: every one refuses it
		expect(set.find((c) => c.id === 'keep_jpeg')?.disabled).toBe(false);
		const oneFileTrashed = photo({ decision: 'keep_jpeg' }, [['jpeg', 'present'], ['raw', 'trashed']]);
		expect(choices([oneFileTrashed]).slice(-1)[0]).toMatchObject({ id: 'restore', label: 'Restore' }); // live, so it still has every decision, plus the way to bring the RAW back
	});
});

describe('leaveInTrashDecision', () => {
	test('takes a restore back to what is still on the NAS', () => {
		expect(leaveInTrashDecision(photo({}, [['jpeg', 'trashed'], ['raw', 'deleted']]))).toBe('reject');
		expect(leaveInTrashDecision(photo({}, [['jpeg', 'present'], ['raw', 'trashed']]))).toBe('keep_jpeg');
		expect(leaveInTrashDecision(photo({}, [['jpeg', 'trashed'], ['raw', 'present']]))).toBe('keep_raw');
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
	test('a photo with nothing left on the NAS is hidden until "In trash" is chosen', () => {
		const culled = photo({ id: 4, decision: 'reject' }, [['jpeg', 'trashed'], ['raw', 'deleted']]);
		const halfTrashed = photo({ id: 5, decision: 'keep_jpeg' }, [['jpeg', 'present'], ['raw', 'trashed']]);
		expect(ids(applyFilters([...all, culled, halfTrashed], []))).toEqual([1, 2, 3, 5]);
		expect(ids(applyFilters([...all, culled, halfTrashed], ['trash']))).toEqual([4, 5]);
	});
	test('several filters show photos that pass any of them, in the original order', () => {
		expect(ids(applyFilters(all, ['keep_jpeg', 'keep_both']))).toEqual([1, 2]);
	});
});
