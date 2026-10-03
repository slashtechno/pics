// Runs before first paint so a dark-mode visitor never sees a light flash. Same rule as theme.svelte.ts.
try {
	const pref = localStorage.getItem('theme');
	const dark = pref === 'dark' || (pref !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches);
	document.documentElement.classList.toggle('dark', dark);
} catch {}
