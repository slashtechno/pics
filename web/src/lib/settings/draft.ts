import type { RuntimeSettings } from './api';

export const DRAFT_KEY = 'pics:settings-draft';

/** A stored draft, if it has the shape of the settings form; anything else is no draft. */
export function parseDraft(raw: unknown): RuntimeSettings | null {
	if (!raw || typeof raw !== 'object') return null;
	const r = raw as Record<string, unknown>;
	const links =
		Array.isArray(r.links) &&
		r.links.every(
			(l) => l && typeof l.text === 'string' && typeof l.url === 'string' && typeof l.watermark === 'boolean'
		);
	const ok = links && typeof r.artist === 'string' && typeof r.trash_days === 'number' && typeof r.backups_keep === 'number';
	return ok ? (r as RuntimeSettings) : null;
}

/** What to show when the page opens: the unsaved draft if it differs from what the server has, else the server's. */
export function openingValue(server: RuntimeSettings, draft: RuntimeSettings | null) {
	const edited = draft !== null && JSON.stringify(draft) !== JSON.stringify(server);
	return { value: edited ? draft : server, restored: edited };
}
