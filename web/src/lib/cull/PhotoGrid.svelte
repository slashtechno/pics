<script lang="ts">
	import Images from '@lucide/svelte/icons/images';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import PhotoGrid from '$lib/components/PhotoGrid.svelte';
	import { Button } from '$lib/components/ui/button';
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
	<EmptyState title="Nothing here" icon={Images}>
		No photos match this filter.
		{#snippet action()}
			<Button variant="outline" onclick={() => cull.setFilter('all')}>Show all photos</Button>
		{/snippet}
	</EmptyState>
{:else}
	<PhotoGrid bind:ref={grid}>
		{#each cull.entries as entry (entry.kind === 'burst' ? `b${entry.burstId}` : entry.photo.id)}
			<Tile {entry} {cull} />
		{/each}
	</PhotoGrid>
{/if}
