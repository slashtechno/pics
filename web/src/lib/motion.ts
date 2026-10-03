import { cubicOut } from 'svelte/easing';
import { fade, fly } from 'svelte/transition';

// svelte/transition ignores prefers-reduced-motion, so every transition in the app goes through these.
const reduced = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Fade for things that appear: 150 ms, opacity only. */
export const appear = (node: Element) => fade(node, { duration: reduced() ? 0 : 150 });

/** Short rise-and-fade for content that arrives after loading. */
export const rise = (node: Element) =>
	fly(node, { y: reduced() ? 0 : 8, duration: reduced() ? 0 : 200, easing: cubicOut });
