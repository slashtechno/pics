/** A tile's place on screen, as `getBoundingClientRect` reports it. */
export type TileRect = { id: number; left: number; top: number; width: number; height: number };

const centreX = (t: TileRect) => t.left + t.width / 2;
const centreY = (t: TileRect) => t.top + t.height / 2;

/**
 * ↑/↓ by what is on screen, not by counting tiles: an expanded burst is its own box with its own column
 * count, so "N tiles along" is not "one row down". Picks the nearest row in that direction, then the tile
 * in it closest to where the cursor is horizontally. Null when there is no row that way.
 */
export function nearestInNextRow(tiles: TileRect[], fromId: number, direction: 1 | -1): number | null {
	const from = tiles.find((t) => t.id === fromId);
	if (!from) return null;
	const beyond = tiles.filter((t) =>
		direction > 0 ? t.top >= from.top + from.height * 0.5 && centreY(t) > from.top + from.height : centreY(t) < from.top
	);
	if (!beyond.length) return null;
	const rowDistance = (t: TileRect) => Math.abs(centreY(t) - centreY(from));
	const nearest = Math.min(...beyond.map(rowDistance));
	const row = beyond.filter((t) => rowDistance(t) <= nearest + from.height / 2);
	return row.reduce((best, t) => (Math.abs(centreX(t) - centreX(from)) < Math.abs(centreX(best) - centreX(from)) ? t : best)).id;
}
