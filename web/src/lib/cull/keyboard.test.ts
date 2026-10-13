import { expect, test } from 'bun:test';
import { duplicates, helpRows } from '$lib/keys';
import { BINDINGS } from './keyboard';

test('no two bindings claim the same key in the grid or the loupe', () => {
	expect(duplicates(BINDINGS, ['grid', 'loupe'])).toEqual([]);
});

test('every help row has text', () => {
	expect(helpRows(BINDINGS).every(([label, help]) => label && help)).toBe(true);
});

import { findBinding } from '$lib/keys';
const press = (key: string, extra: Partial<KeyboardEventInit> = {}) => ({ key, ...extra }) as KeyboardEvent;

test('? works though it needs Shift; Shift+arrow extends in the grid but steps in the loupe', () => {
	expect(findBinding(BINDINGS, press('?', { shiftKey: true }), 'grid')?.label).toBe('?');
	expect(findBinding(BINDINGS, press('ArrowLeft', { shiftKey: true }), 'grid')?.label).toBe('Shift + arrows');
	expect(findBinding(BINDINGS, press('ArrowLeft', { shiftKey: true }), 'loupe')?.label).toBe('← →');
	expect(findBinding(BINDINGS, press('a', { metaKey: true }), 'grid')?.label).toBe('⌘ A');
	expect(findBinding(BINDINGS, press('a'), 'grid')?.label).toBe('A');
});
