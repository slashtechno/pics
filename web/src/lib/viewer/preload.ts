const loaded = new Set<string>();

/** Start fetching images the viewer will probably show next, so arrowing through photos doesn't flash a blank. */
export function preload(urls: (string | null | undefined)[]) {
	for (const url of urls) {
		if (!url || loaded.has(url)) continue;
		loaded.add(url);
		new Image().src = url;
	}
}
