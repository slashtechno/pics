/** Starts a browser download of `href` by clicking a throwaway link. */
export function saveUrl(href: string, filename = '') {
	const a = document.createElement('a');
	a.href = href;
	a.download = filename;
	a.click();
}

/** Phones (over https) can hand a file to another app; everywhere else a JPEG just downloads. */
export const canShareFiles =
	typeof navigator !== 'undefined' &&
	typeof navigator.canShare === 'function' &&
	navigator.canShare({ files: [new File([''], 'a.jpg', { type: 'image/jpeg' })] });
