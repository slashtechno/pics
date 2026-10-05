// The bits of Bun's test runner the *.test.ts files use, so svelte-check can type them without the bun-types package.
declare module 'bun:test' {
	interface Matchers {
		toBe(expected: unknown): void;
		toEqual(expected: unknown): void;
		toBeNull(): void;
		toContain(item: unknown): void;
		toHaveLength(length: number): void;
		toMatchObject(shape: object): void;
	}
	export function describe(name: string, body: () => void): void;
	export function test(name: string, body: () => void): void;
	export function expect(actual: unknown): Matchers;
}
