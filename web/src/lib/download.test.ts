import { expect, test } from 'bun:test';
import { downloadName } from './download';

test('a download is saved under its exact name, not the ASCII stand-in', () => {
	const header = `attachment; filename="caf_ 1.jpg"; filename*=UTF-8''caf%C3%A9%201.jpg`;
	expect(downloadName(header)).toBe('café 1.jpg');
	expect(downloadName('attachment; filename="DSC_1.jpg"')).toBe('DSC_1.jpg');
	expect(downloadName(null)).toBe(undefined);
});
