/** `press()` says yes once, then no for `ms`: a double click or a held key buys one download render, not two. */
export function guard(ms = 2000) {
	let busy = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	return {
		get busy() {
			return busy;
		},
		press(): boolean {
			if (busy) return false;
			busy = true;
			clearTimeout(timer);
			timer = setTimeout(() => (busy = false), ms);
			return true;
		}
	};
}
