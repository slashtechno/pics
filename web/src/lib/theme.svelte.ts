import { browser } from '$app/environment';

export type ThemePref = 'system' | 'light' | 'dark';

const KEY = 'theme';
const dark = browser ? matchMedia('(prefers-color-scheme: dark)') : null;

function read(): ThemePref {
	try {
		const v = localStorage.getItem(KEY);
		return v === 'light' || v === 'dark' ? v : 'system';
	} catch {
		return 'system';
	}
}

/** Light/dark preference. "system" follows the OS; the choice is remembered per browser. */
class Theme {
	pref = $state<ThemePref>(browser ? read() : 'system');
	#systemDark = $state(dark?.matches ?? false);
	resolved = $derived<'light' | 'dark'>(this.pref === 'system' ? (this.#systemDark ? 'dark' : 'light') : this.pref);

	constructor() {
		dark?.addEventListener('change', (e) => (this.#systemDark = e.matches));
		$effect.root(() => {
			$effect(() => {
				document.documentElement.classList.toggle('dark', this.resolved === 'dark');
			});
		});
	}

	set(pref: ThemePref) {
		this.pref = pref;
		try {
			if (pref === 'system') localStorage.removeItem(KEY);
			else localStorage.setItem(KEY, pref);
		} catch {
			// private mode: the choice just doesn't persist
		}
	}
}

export const theme = new Theme();
