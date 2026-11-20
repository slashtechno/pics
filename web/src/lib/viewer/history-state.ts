/**
 * Whether this history entry is one a viewer pushed. SvelteKit keeps an entry's state under this key of `history.state`;
 * its `page.state` is empty after a reload (it fills only on Back and Forward), so the reload case has to read it here.
 */
export const pushedByViewer = (state: unknown): boolean =>
	(state as { 'sveltekit:states'?: { viewer?: unknown } } | null)?.['sveltekit:states']?.viewer === true;
