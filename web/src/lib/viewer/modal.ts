/** Elements that stay usable over a full-screen viewer: toasts, and bars the viewer deliberately leaves on top. */
const KEEP = '[data-sonner-toaster], [aria-label^="Notifications"], [data-keep-interactive]';

/**
 * Makes a full-screen viewer behave as a modal without being a dialog component: everything else in the app
 * becomes `inert` (not focusable, not clickable, hidden from screen readers), focus moves into the viewer, and on
 * close it goes back to `restoreFocus()` (the tile the viewer was showing) or whatever had it before.
 * (Dialogs opened from inside the viewer are portalled to <body>, outside the app root, so they are not affected.)
 */
export function modal(node: HTMLElement, options: { restoreFocus?: () => HTMLElement | null } = {}) {
	const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
	const marked: Element[] = [];
	for (let el: HTMLElement = node; el.parentElement && el.parentElement !== document.body; el = el.parentElement)
		for (const sibling of el.parentElement.children)
			if (sibling !== el && !sibling.hasAttribute('inert') && !sibling.matches(KEEP) && sibling.tagName !== 'SCRIPT') {
				sibling.setAttribute('inert', '');
				marked.push(sibling);
			}
	node.focus({ preventScroll: true });
	return {
		destroy() {
			for (const el of marked) el.removeAttribute('inert');
			(options.restoreFocus?.() ?? before)?.focus({ preventScroll: true });
		}
	};
}
