export const CHOICES_KEY = 'pics:import-choices';

export type Choices = { path: string; eventId: number | null; eventFolder: string | null; subfolder: string; mirror: boolean; reimport: boolean };

/** Stored choices, if they have the shape written; anything else is no memory. */
export function parseChoices(raw: unknown): Choices | null {
	if (!raw || typeof raw !== 'object') return null;
	const r = raw as Record<string, unknown>;
	const ok =
		typeof r.path === 'string' &&
		r.path !== '' &&
		(r.eventId === null || Number.isInteger(r.eventId)) &&
		(r.eventFolder === null || typeof r.eventFolder === 'string') && // which event the id meant: ids are reused
		typeof r.subfolder === 'string' &&
		typeof r.mirror === 'boolean' &&
		(r.reimport === undefined || typeof r.reimport === 'boolean'); // a tab opened before the option existed
	return ok ? ({ ...r, reimport: r.reimport ?? false } as Choices) : null;
}
