<script lang="ts">
	import type { Snippet } from 'svelte';
	import { cn } from '$lib/utils';

	// Every photo grid in the app uses this column rule, so tiles are the same size everywhere.
	let {
		ref = $bindable(),
		class: className,
		children
	}: { ref?: HTMLElement; class?: string; children: Snippet } = $props();
</script>

<div
	bind:this={ref}
	class={cn('grid grid-cols-[repeat(auto-fill,minmax(clamp(140px,20vw,220px),1fr))] gap-2', className)}
>
	{@render children()}
</div>
