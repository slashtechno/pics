/** Starts a browser download of `href` by clicking a throwaway link. */
export function saveUrl(href: string, filename = '') {
	const a = document.createElement('a');
	a.href = href;
	a.download = filename;
	a.click();
}

/** The file name in a Content-Disposition header. `filename*` holds the exact name; `filename` is an ASCII stand-in. */
export function downloadName(header: string | null): string | undefined {
	const exact = /filename\*=UTF-8''([^;]+)/i.exec(header ?? '')?.[1];
	return exact ? decodeURIComponent(exact) : /filename="([^"]+)"/.exec(header ?? '')?.[1];
}

/** Phones (over https) can hand a file to another app; everywhere else a JPEG just downloads. */
export const canShareFiles =
	typeof navigator !== 'undefined' &&
	typeof navigator.canShare === 'function' &&
	navigator.canShare({ files: [new File([''], 'a.jpg', { type: 'image/jpeg' })] });
