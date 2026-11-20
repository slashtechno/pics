/** Per-tab memory (sessionStorage) for where you were and what you had half-typed. It survives a reload and "reopen closed tab",
 *  not a brand-new tab: that is the price of it never leaking between two tabs on the same event.
 *  Every access can throw (private windows, blocked site data), and the page must work without it, so failures are silent. */
export function recall<T>(key: string, valid: (raw: unknown) => T | null): T | null {
	try {
		const text = sessionStorage.getItem(key);
		return text === null ? null : valid(JSON.parse(text));
	} catch {
		return null;
	}
}

export function remember(key: string, value: unknown) {
	try {
		sessionStorage.setItem(key, JSON.stringify(value));
	} catch {
		// full or unavailable: the next reload simply starts fresh
	}
}

export function forget(key: string) {
	try {
		sessionStorage.removeItem(key);
	} catch {
		// nothing stored to forget
	}
}
