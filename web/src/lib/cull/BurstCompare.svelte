<script lang="ts">
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { cn } from '$lib/utils';
	import { largeUrl } from './api';
	import type { Cull } from './cull.svelte';
	import { DECISIONS } from './labels';

	// Rows are minmax(0,1fr), not auto: a portrait frame's own height would otherwise stretch the row past the viewport.
	// Up to four frames of the current burst side by side, so neighbours are always in view.
	let { cull }: { cull: Cull } = $props();
	const COMPARE = 4;
	const frames = $derived.by(() => {
		const i = cull.burst.findIndex((f) => f.id === cull.cursor);
		const start = Math.max(0, Math.min(i - 1, cull.burst.length - COMPARE));
		return cull.burst.slice(start, start + COMPARE);
	});
</script>

<div class="grid size-full grid-cols-2 auto-rows-[minmax(0,1fr)] gap-2 sm:grid-cols-(--n)" style:--n="repeat({frames.length}, minmax(0, 1fr))">
	{#each frames as f (f.id)}
		<button
			class={cn(
				'grid min-h-0 grid-rows-[minmax(0,1fr)_auto] gap-1 rounded-lg border-2 border-transparent p-1 focus-ring',
				f.id === cull.cursor && 'border-primary'
			)}
			data-cursor-surface
			onclick={() => cull.goTo(f.id)}
		>
			<PhotoImage src={largeUrl(f.id, f.preview_rev)} alt={f.stem} fit="contain" lazy={false} class={cn(f.decision === 'reject' && 'opacity-35')} />
			<span class="text-xs text-muted-foreground">
				{cull.burst.indexOf(f) + 1}/{cull.burst.length}
				{#if f.burst_best}<b class="text-foreground">· sharpest</b>{/if}
				· {DECISIONS[f.decision].short}
			</span>
		</button>
	{/each}
</div>
