/** What `begin` hands back: pass it to `accept` / `isCurrent` once the read returns. */
export type ReadTicket = { seq: number; editsBefore: number; started: number };

/**
 * Keeps a list read from overwriting newer state. Two ways a read goes stale: another read started after it
 * (a slow poll must not beat a newer sort), or an edit was on its way to the server while it ran (the list may
 * pre-date the edit and undo it on screen). A stale read is dropped; one that overlapped an edit is re-run
 * once the last edit lands.
 */
export class LoadGate {
	private seq = 0;
	private inflight = 0;
	/** Edits begun so far: a read that saw this number change while it ran may pre-date one, even if it has since landed. */
	private started = 0;
	private wanted = false;
	private idleWaiters: (() => void)[] = [];

	/** `reload` runs the read again; the gate calls it when a dropped read left the list possibly out of date. */
	constructor(private reload: () => void) {}

	begin(): ReadTicket {
		return { seq: ++this.seq, editsBefore: this.inflight, started: this.started };
	}

	/** Still the latest read? Errors from older reads are not worth showing. */
	isCurrent(t: ReadTicket) {
		return t.seq === this.seq;
	}

	/** True when the read's answer may replace the list; otherwise it was stale or is queued to run again. */
	accept(t: ReadTicket) {
		if (!this.isCurrent(t)) return false;
		if (t.editsBefore === 0 && this.inflight === 0 && t.started === this.started) return true;
		// Edits still out: re-read when the last lands. All landed already: re-read now.
		if (this.inflight > 0) this.wanted = true;
		else this.reload();
		return false;
	}

	/** Resolves once no edit is on its way to the server (at once, if none is). For reads that must see them. */
	idle(): Promise<void> {
		return this.inflight === 0 ? Promise.resolve() : new Promise((resolve) => this.idleWaiters.push(resolve));
	}

	/** Ask for a fresh read after the edits in flight land (the server may have refused part of one). */
	reloadAfterEdits() {
		this.wanted = true;
	}

	/** Run an edit that talks to the server. `reloadIfItFails`: part of it may have landed, so re-read to see what did. */
	async edit<T>(run: () => Promise<T>, reloadIfItFails = false): Promise<T> {
		this.inflight++;
		this.started++;
		try {
			return await run();
		} catch (e) {
			if (reloadIfItFails) this.wanted = true;
			throw e;
		} finally {
			this.inflight--;
			if (this.inflight === 0) for (const resolve of this.idleWaiters.splice(0)) resolve();
			if (this.wanted && this.inflight === 0) {
				this.wanted = false;
				this.reload();
			}
		}
	}
}
