<script lang="ts">
	import EmptyState from '$lib/ui/EmptyState.svelte';
	import type { Cull } from './cull.svelte';
	import Tile from './Tile.svelte';

	let { cull }: { cull: Cull } = $props();
	let grid = $state<HTMLElement>();

	// ↑/↓ move by one row, so the cull state needs to know how many columns fit
	$effect(() => {
		if (!grid) return;
		const el = grid;
		const measure = () => (cull.columns = getComputedStyle(el).gridTemplateColumns.split(' ').length || 1);
		const observer = new ResizeObserver(measure);
		observer.observe(el);
		return () => observer.disconnect();
	});
</script>

{#if cull.loaded && cull.entries.length === 0}
	<EmptyState title="Nothing here">No photos match this filter.</EmptyState>
{:else}
	<div class="grid" role="grid" bind:this={grid}>
		{#each cull.entries as entry (entry.kind === 'burst' ? `b${entry.burstId}` : entry.photo.id)}
			<Tile {entry} {cull} />
		{/each}
	</div>
{/if}

<style>
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
		gap: var(--space-2);
	}
</style>
