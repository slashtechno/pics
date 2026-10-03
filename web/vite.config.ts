import adapter from '@sveltejs/adapter-static';
import tailwindcss from '@tailwindcss/vite';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

// In dev, API calls go to the hub (or set PROOFS_API=http://127.0.0.1:5180 to work on the import page).
const api = process.env.PROOFS_API ?? 'http://127.0.0.1:8000';

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) => (filename.split(/[/\\]/).includes('node_modules') ? undefined : true)
			},
			// A static single-page app; the Python servers serve build/ and fall back to index.html.
			adapter: adapter({ fallback: 'index.html' }),
			// SvelteKit writes this as a <meta> tag with hashes of its own inline scripts. The hub's
			// response header deliberately leaves script-src to this tag.
			csp: {
				mode: 'hash',
				directives: {
					'default-src': ['self'],
					'script-src': ['self'],
					'style-src': ['self', 'unsafe-inline'],
					'img-src': ['self', 'blob:', 'data:'],
					'connect-src': ['self'],
					'object-src': ['none'],
					'base-uri': ['none']
				}
			}
		})
	],
	// Keep the browser's Host header: the hub refuses cookie-authenticated writes whose Origin doesn't
	// match Host (CSRF check), and Vite's string shorthand would rewrite Host to the hub's address.
	server: { proxy: { '/api': { target: api, changeOrigin: false } } }
});
