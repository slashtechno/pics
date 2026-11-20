import { describe, expect, test } from 'bun:test';
import type { RuntimeSettings } from './api';
import { openingValue, parseDraft } from './draft';

const server: RuntimeSettings = { links: [], artist: 'A', trash_days: 14, backups_keep: 7 };

describe('settings draft', () => {
	test('a draft must have the form of the settings', () => {
		expect(parseDraft(server)).toEqual(server);
		for (const bad of [null, 3, {}, { ...server, trash_days: '14' }, { ...server, links: [{ text: 'x' }] }]) expect(parseDraft(bad)).toBeNull();
	});

	test('an unsaved edit wins over the server; an identical draft is not an edit', () => {
		expect(openingValue(server, { ...server, artist: 'B' })).toEqual({ value: { ...server, artist: 'B' }, restored: true });
		expect(openingValue(server, { ...server })).toEqual({ value: server, restored: false });
		expect(openingValue(server, null).restored).toBe(false);
	});
});
