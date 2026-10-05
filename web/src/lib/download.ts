/** Starts a browser download of `href` by clicking a throwaway link. */
export function saveUrl(href: string, filename = '') {
	const a = document.createElement('a');
	a.href = href;
	a.download = filename;
	a.click();
}
