<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import Images from '@lucide/svelte/icons/images';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import PhotoGrid from '$lib/components/PhotoGrid.svelte';
	import { Button } from '$lib/components/ui/button';
	import type { Cull } from './cull.svelte';
	import Tile from './Tile.svelte';
	import { groupExpanded } from './entries';

	let { cull }: { cull: Cull } = $props();
	let grid = $state<HTMLElement>();
	const sections = $derived(groupExpanded(cull.entries));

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
		{#each sections as section (section.kind === 'group' ? `g${section.burstId}` : section.kind === 'burst' ? `b${section.burstId}` : section.photo.id)}
			{#if section.kind === 'group'}
				<!-- The expanded burst: one outlined box so the frames read as a group, with a single place to collapse. -->
				<div class="col-span-full rounded-xl border border-primary/30 bg-primary/5 p-2">
					<div class="mb-1.5 flex items-center justify-between gap-2 text-xs text-muted-foreground">
						<span class="font-mono">Burst · {section.frames.length} frames</span>
						<Button
							variant="outline"
							size="xs"
							class="rounded-full"
							onclick={() => cull.toggleBurst(section.burstId)}
						>
							<ChevronLeft />Collapse
						</Button>
					</div>
					<PhotoGrid>
						{#each section.frames as frame (frame.photo.id)}
							<Tile entry={frame} {cull} />
						{/each}
					</PhotoGrid>
				</div>
			{:else}
				<Tile entry={section} {cull} />
			{/if}
		{/each}
	</PhotoGrid>
{/if}