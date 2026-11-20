// See https://svelte.dev/docs/kit/types#app.d.ts
// for information about these interfaces
declare global {
	namespace App {
		// interface Error {}
		// interface Locals {}
		// interface PageData {}
		interface PageState {
			/** Set on the history entry a full-screen viewer pushed (`lib/viewer/history.ts`). */
			viewer?: true;
		}
		// interface Platform {}
	}
}

export {};
