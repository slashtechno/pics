<script lang="ts">
	import type { Snippet } from 'svelte';
	import { cn } from '$lib/utils';

	// A small label with an optional coloured dot. `overlay` is for sitting on top of a photo.
	let {
		dot,
		overlay = false,
		class: className,
		children
	}: { dot?: string; overlay?: boolean; class?: string; children: Snippet } = $props();
</script>

<span
	class={cn(
		'inline-flex h-5 items-center gap-1.5 rounded-full px-2 text-[11px] font-medium whitespace-nowrap',
		overlay ? 'bg-black/65 text-white backdrop-blur-sm' : 'border bg-card text-card-foreground',
		className
	)}
>
	{#if dot}<span class={cn('size-1.5 rounded-full', dot)}></span>{/if}
	{@render children()}
</span>
