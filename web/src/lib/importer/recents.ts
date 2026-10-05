const KEY = 'pics.recent-folders';

/** Folders picked before, newest first. Storage can be blocked or hold junk: that just means no recents. */
export function loadRecents(): string[] {
	try {
		const parsed: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]');
		return Array.isArray(parsed) ? parsed.filter((r): r is string => typeof r === 'string') : [];
	} catch {
		return [];
	}
}

/** Puts `path` first and keeps the latest five. */
export function saveRecent(recents: string[], path: string): string[] {
	const next = [path, ...recents.filter((r) => r !== path)].slice(0, 5);
	try {
		localStorage.setItem(KEY, JSON.stringify(next));
	} catch {
		// Blocked storage: the list still works for this visit.
	}
	return next;
}
