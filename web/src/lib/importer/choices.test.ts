import { expect, test } from 'bun:test';
import { parseChoices } from './choices';

test('stored import choices need their exact shape', () => {
	const good = { path: '/Volumes/CARD', eventId: 3, eventFolder: '/photos/e', subfolder: '', mirror: false, reimport: true };
	expect(parseChoices(good)).toEqual(good);
	const { reimport, ...older } = good;
	expect(parseChoices(older)).toEqual({ ...older, reimport: false });
	expect(parseChoices({ ...good, eventId: null })?.eventId).toBeNull();
	for (const bad of [null, 'x', {}, { ...good, path: '' }, { ...good, mirror: 'no' }, { ...good, reimport: 'yes' }, { ...good, eventId: '3' }]) expect(parseChoices(bad)).toBeNull();
});
