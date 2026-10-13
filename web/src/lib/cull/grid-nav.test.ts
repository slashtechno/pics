import { describe, expect, test } from 'bun:test';
import { nearestInNextRow, type TileRect } from './grid-nav';

const tile = (id: number, left: number, top: number, width = 100): TileRect => ({ id, left, top, width, height: 80 });
// Row 1: 1 2 3 (four columns wide); an expanded burst box below it with 3 columns of wider tiles; then a lone tile.
const tiles = [
	tile(1, 0, 0), tile(2, 100, 0), tile(3, 200, 0), tile(4, 300, 0),
	tile(5, 0, 100, 133), tile(6, 133, 100, 133), tile(7, 266, 100, 133),
	tile(8, 0, 200)
];

describe('nearestInNextRow', () => {
	test('lands under the cursor even when the next row has a different column count', () => {
		expect(nearestInNextRow(tiles, 4, 1)).toBe(7);
		expect(nearestInNextRow(tiles, 1, 1)).toBe(5);
		expect(nearestInNextRow(tiles, 2, 1)).toBe(6);
	});
	test('goes up the same way', () => {
		expect(nearestInNextRow(tiles, 7, -1)).toBe(4);
		expect(nearestInNextRow(tiles, 8, -1)).toBe(5);
	});
	test('stays put at the first and last row', () => {
		expect(nearestInNextRow(tiles, 1, -1)).toBeNull();
		expect(nearestInNextRow(tiles, 8, 1)).toBeNull();
	});
});
