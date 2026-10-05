/** One press, one expensive request.
 *
 *  A download here is work — a render, a watermark, an embedded mark, a security-log line — so a double
 *  click, or a finger resting on the `e` key, shouldn't buy two of them. `press()` says yes once and then
 *  no for `ms`, which also lets a button show itself as busy. */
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
