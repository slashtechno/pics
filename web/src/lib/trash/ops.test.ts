import { describe, expect, test } from 'bun:test';
import { isOp, outcome, type OperationOut } from './ops';

const op = (over: Partial<OperationOut> = {}): OperationOut => ({
	id: 1, kind: 'apply', event_id: 3, running: false, done: 2, total: 2, counts: {}, errors: [], failure: null, ...over
});

describe('outcome', () => {
	test('an apply says what moved and what came back', () => {
		expect(outcome(op({ counts: { trashed: 3, restored: 1 } }))).toEqual({ tone: 'success', text: 'Moved 3 files to the trash. Restored 1 file.' });
	});
	test('files that failed make it a warning, and an empty run says nothing changed', () => {
		expect(outcome(op({ counts: { trashed: 0, restored: 0 }, errors: ['a.jpg: x'] }))).toEqual({ tone: 'warn', text: 'Nothing changed.' });
	});
	test('a crashed operation says to run it again', () => {
		const o = outcome(op({ failure: 'NAS unreachable' }));
		expect(o.tone).toBe('error');
		expect(o.text).toContain('Run it again');
	});
	test('a gallery delete that left files behind is a warning', () => {
		expect(outcome(op({ kind: 'delete_event', counts: { moved: 1, left: 2 } })).tone).toBe('warn');
	});
});

test('isOp matches the kind, and the event only when asked', () => {
	expect(isOp(op(), 'apply', 3)).toBe(true);
	expect(isOp(op(), 'apply', 4)).toBe(false);
	expect(isOp(op(), 'empty_trash')).toBe(false);
	expect(isOp(null, 'apply')).toBe(false);
});
