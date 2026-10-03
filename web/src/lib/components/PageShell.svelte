<script lang="ts">
	import type { Snippet } from 'svelte';
	import { rise } from '$lib/motion';
	import { cn } from '$lib/utils';

	// narrow: login. form: import and share pages. default: lists. wide: photo grids.
	let {
		size = 'default',
		class: className,
		children
	}: { size?: 'narrow' | 'form' | 'default' | 'wide'; class?: string; children: Snippet } = $props();
	const widths = { narrow: 'max-w-md', form: 'max-w-2xl', default: 'max-w-5xl', wide: 'max-w-none' };
</script>

<main in:rise class={cn('mx-auto grid w-full grid-cols-[minmax(0,1fr)] gap-6 px-4 py-6 sm:px-6', widths[size], className)}>
	{@render children()}
</main>
