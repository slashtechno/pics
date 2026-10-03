import { defineConfig } from '@hey-api/openapi-ts';

// Typed API clients, generated from the schemas `uv run proofs gen` writes. Output is gitignored.
const job = (name: string) => ({
	input: `./openapi/${name}.json`,
	output: `./src/lib/api/${name}`,
	plugins: [
		'@hey-api/client-fetch',
		{ name: '@hey-api/sdk' as const, responseStyle: 'data' as const }
	]
});

export default defineConfig([job('hub'), job('importer')]);
