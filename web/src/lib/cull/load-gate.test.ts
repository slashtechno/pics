import { describe, expect, test } from 'bun:test';
import { LoadGate } from './load-gate';

const outcome = (p: Promise<unknown>) => p.then(() => 'ok', (e: Error) => e.message);

const later = () => {
	let done!: () => void;
	const promise = new Promise<void>((r) => (done = r));
	return { promise, done };
};

describe('LoadGate', () => {
	test('a read that is no longer the latest is dropped', () => {
		const gate = new LoadGate(() => {});
		const slow = gate.begin();
		const fresh = gate.begin();
		expect(gate.accept(slow)).toBe(false);
		expect(gate.accept(fresh)).toBe(true);
	});

	test('idle waits for every edit in flight, and is immediate when there is none', async () => {
		const gate = new LoadGate(() => {});
		await gate.idle();
		const first = later();
		const second = later();
		const a = gate.edit(() => first.promise);
		const b = gate.edit(() => second.promise);
		let idle = false;
		const waiting = gate.idle().then(() => (idle = true));
		first.done();
		await a;
		await Promise.resolve();
		expect(idle).toBe(false); // one edit is still out
		second.done();
		await b;
		await waiting;
		expect(idle).toBe(true);
	});

	test('a read that overlapped an edit is dropped and re-run once the edit lands', async () => {
		let reloads = 0;
		const gate = new LoadGate(() => reloads++);
		const sent = later();
		const edit = gate.edit(() => sent.promise);
		const read = gate.begin();
		expect(gate.accept(read)).toBe(false);
		expect(reloads).toBe(0);
		sent.done();
		await edit;
		expect(reloads).toBe(1);
	});

	test('a read that began before an edit that has since landed is dropped and re-run at once', async () => {
		let reloads = 0;
		const gate = new LoadGate(() => reloads++);
		const read = gate.begin();
		await gate.edit(async () => {});
		expect(gate.accept(read)).toBe(false);
		expect(reloads).toBe(1);
	});

	test('reloads once, after the last of several edits', async () => {
		let reloads = 0;
		const gate = new LoadGate(() => reloads++);
		const a = later();
		const b = later();
		const first = gate.edit(() => a.promise);
		const second = gate.edit(() => b.promise);
		gate.reloadAfterEdits();
		a.done();
		await first;
		expect(reloads).toBe(0);
		b.done();
		await second;
		expect(reloads).toBe(1);
	});

	test('an edit that fails asks for a re-read only when told to', async () => {
		let reloads = 0;
		const gate = new LoadGate(() => reloads++);
		expect(await outcome(gate.edit(() => Promise.reject(new Error('x'))))).toBe('x');
		expect(reloads).toBe(0);
		expect(await outcome(gate.edit(() => Promise.reject(new Error('y')), true))).toBe('y');
		expect(reloads).toBe(1);
	});

	test('with no edits around, a latest read is accepted and nothing reloads', () => {
		let reloads = 0;
		const gate = new LoadGate(() => reloads++);
		expect(gate.accept(gate.begin())).toBe(true);
		expect(reloads).toBe(0);
	});
});
