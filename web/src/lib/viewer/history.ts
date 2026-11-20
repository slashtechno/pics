import { pushState, replaceState } from '$app/navigation';

/**
 * Makes the browser's Back button (and a phone's back swipe) close a full-screen viewer instead of leaving the page.
 * Opening adds one history entry; closing from inside the page takes it back off, so Back never re-opens a viewer you closed.
 * The page forwards `window` popstate to `popped()`.
 */
export class ViewerHistory {
	private pushed = false;

	constructor(private onBack: () => void) {}

	/** The viewer opened (or moved to another photo): `url` is the address to show, omitted to keep the current one. */
	show(url?: string) {
		if (this.pushed) replaceState(url ?? '', {});
		else {
			pushState(url ?? '', {});
			this.pushed = true;
		}
	}

	/** The page was reloaded with the viewer open: the entry it pushed is still the current one, so don't push another. */
	adopt() {
		this.pushed = true;
	}

	/** The viewer closed from inside the page. Returns whether an entry was removed. */
	hide() {
		if (!this.pushed) return false;
		this.pushed = false;
		history.back();
		return true;
	}

	/** The browser went back while the viewer was open: close it. */
	popped() {
		if (!this.pushed) return;
		this.pushed = false;
		this.onBack();
	}
}
