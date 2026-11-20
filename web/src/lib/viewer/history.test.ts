import { expect, test } from 'bun:test';
import { pushedByViewer } from './history-state';

test('an entry counts as the viewer\'s only when it carries the viewer mark', () => {
	expect(pushedByViewer({ 'sveltekit:states': { viewer: true } })).toBe(true);
	expect(pushedByViewer({ 'sveltekit:states': {} })).toBe(false); // arrived by a link
	expect(pushedByViewer(null)).toBe(false);
	expect(pushedByViewer({})).toBe(false);
});
