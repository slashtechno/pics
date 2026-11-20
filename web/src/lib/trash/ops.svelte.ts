import { ApiError } from '$lib/api/client';
import { currentOperationApiFileOpsGet } from '$lib/api/hub/sdk.gen';
import { notify } from '$lib/toast';
import { outcome, type OperationOut } from './ops';

const POLL_MS = 1000;

/**
 * The one file operation the hub is running (apply, empty trash, delete or restore a gallery), as this tab
 * sees it. The server owns the state, so a reload finds the operation still running and carries on showing
 * it: every page asks `refresh()` when it opens, and polling runs for as long as something is running.
 * A finish seen here is announced once with a toast, then `onFinish` listeners reload what they show.
 */
class FileOps {
	op = $state<OperationOut | null>(null);
	private starting = $state(false); // only while the POST that starts one is in flight
	private watching: number | null = null; // the running operation this tab has seen, so its finish is announced
	private timer: ReturnType<typeof setTimeout> | undefined;
	private listeners = new Set<() => void>();

	get running() {
		return this.op?.running ?? false;
	}

	/** Whether to disable the buttons that start an operation: the hub runs one at a time, whoever started it. */
	get busy() {
		return this.starting || this.running;
	}

	/** Ask the server what is running; call when a page opens. */
	refresh = async () => {
		try {
			this.adopt((await currentOperationApiFileOpsGet({ throwOnError: true })) ?? null, false);
		} catch {
			this.schedule(); // the hub may be restarting: keep the last state and try again
		}
	};

	/** Start an operation: `request` is the POST, which answers with the operation, already running. */
	async start(request: () => Promise<OperationOut>) {
		this.starting = true;
		try {
			this.adopt(await request(), true);
		} catch (e) {
			// Refused because another is running (started in another tab, say): find out which, so its bar shows here
			if (e instanceof ApiError && e.status === 409) void this.refresh();
			throw e;
		} finally {
			this.starting = false;
		}
	}

	/** Runs after any operation this tab saw end. Returns the way to stop listening. */
	onFinish(listener: () => void) {
		this.listeners.add(listener);
		return () => void this.listeners.delete(listener);
	}

	private adopt(op: OperationOut | null, started: boolean) {
		this.op = op;
		if (op?.running) {
			this.watching = op.id;
			this.schedule();
		} else if (this.watching !== null || started) {
			// Ended while we watched, or finished before the POST even answered. A null op is a hub that
			// restarted mid-way: the listeners reload, and the plan or trash shows what is left.
			this.watching = null;
			if (op) notify(outcome(op).tone, outcome(op).text, op.errors[0], { id: `file-op-${op.id}` });
			this.listeners.forEach((l) => l());
		}
	}

	private schedule() {
		clearTimeout(this.timer);
		if (this.watching !== null) this.timer = setTimeout(this.refresh, POLL_MS);
	}
}

export const fileOps = new FileOps();
