import { describe, expect, test } from 'bun:test';
import { bytes, plural } from './format';

describe('bytes', () => {
	test('stays in whole bytes below 1000', () => {
		expect(bytes(0)).toBe('0 B');
		expect(bytes(999)).toBe('999 B');
	});

	test('keeps one decimal below 10 of a unit, so "1.5 MB" has a point to lose', () => {
		expect(bytes(1000)).toBe('1.0 KB');
		expect(bytes(1_500_000)).toBe('1.5 MB');
		expect(bytes(1_500_000)).toContain('.');
	});

	test('drops the decimal from 10 of a unit up', () => {
		expect(bytes(10_000)).toBe('10 KB');
		expect(bytes(2_340_000_000)).toBe('2.3 GB');
		expect(bytes(15_000_000)).toBe('15 MB');
	});

	test('stops at TB', () => {
		expect(bytes(5e15)).toBe('5000 TB');
	});
});

describe('plural', () => {
	test('only 1 is singular', () => {
		expect(plural(0, 'file')).toBe('0 files');
		expect(plural(1, 'file')).toBe('1 file');
		expect(plural(2, 'file')).toBe('2 files');
	});
});
