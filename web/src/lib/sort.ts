/** The two orders a gallery can be in — the server's names for them (hub/photos/order.py).
 *
 *  One place, because the same pair is offered three times (your cull grid, the guest gallery, and the
 *  event setting guests inherit); the labels below are the only wording for them. */
export type Sort = 'best' | 'time';

export const SORTS = [
	{ value: 'best', label: 'Best first', hint: 'stars (unrated = 3), then as shot' },
	{ value: 'time', label: 'Capture order', hint: 'as shot' }
] as const;
