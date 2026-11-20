import { pushState, replaceState } from '$app/navigation';
import { pushedByViewer } from './history-state';

/** Read as this module loads, before SvelteKit hydrates and rewrites the entry's state. Only the first viewer of a document can be on it. */
let loadedOnViewerEntry = typeof history !== 'undefined' && pushedByViewer(history.state);

/**
 * Makes the browser's Back button (and a phone's back swipe) close a full-screen viewer instead of leaving the page.
 * Opening adds one history entry; closing from inside the page takes it back off, so Back never re-opens a viewer you closed.
 * The page forwards `window` popstate to `popped()`.
 */
export class ViewerHistory {
	private pushed = false;
	/** Taken once, by the first viewer of the document: a later one (after in-app navigation) is never on that entry. */
	private enteredOnOurEntry = loadedOnViewerEntry;

	constructor(private onBack: () => void) {
		loadedOnViewerEntry = false;
	}

	/** The viewer opened (or moved to another photo): `url` is the address to show, omitted to keep the current one. */
	show(url?: string) {
		if (this.pushed) replaceState(url ?? '', { viewer: true });
		else {
			pushState(url ?? '', { viewer: true });
			this.pushed = true;
		}
	}

	/** The viewer was opened again by a reload: if the entry it pushed is still the current one, don't push another.
	 *  Arriving by a link carries no such entry, and Back from there would leave the page. */
	adopt() {
		this.pushed = this.enteredOnOurEntry;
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
