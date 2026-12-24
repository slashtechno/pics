<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import Images from '@lucide/svelte/icons/images';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import PhotoGrid from '$lib/components/PhotoGrid.svelte';
	import { Button } from '$lib/components/ui/button';
	import type { Cull } from './cull.svelte';
	import Tile from './Tile.svelte';
	import { groupExpanded } from './entries';
	import { nearestInNextRow } from './grid-nav';

	let { cull }: { cull: Cull } = $props();
	let grid = $state<HTMLElement>();
	const sections = $derived(groupExpanded(cull.entries));

	const tileButton = (id: number) => grid?.querySelector<HTMLElement>(`[data-photo-id="${id}"] [data-cursor-surface]`) ?? null;

	// ↑/↓ go by where tiles are on screen: an expanded burst is its own box with its own column count.
	$effect(() => {
		cull.rowFinder = (from, direction) => {
			const tiles = [...(grid?.querySelectorAll<HTMLElement>('[data-photo-id]') ?? [])].map((el) => {
				const r = el.getBoundingClientRect();
				return { id: Number(el.dataset.photoId), left: r.left, top: r.top, width: r.width, height: r.height };
			});
			return nearestInNextRow(tiles, from, direction);
		};
		return () => (cull.rowFinder = null);
	});

	// Keep the cursor on screen — and keyboard focus with it, if you were already on a tile (so a screen reader follows,
	// and Tab continues from where you are). The loupe covers the grid, so nothing to scroll then.
	$effect(() => {
		const id = cull.cursor;
		if (id === null || cull.loupe) return;
		const button = tileButton(id);
		if (!button) return;
		button.closest<HTMLElement>('[data-photo-id]')?.scrollIntoView({ block: 'nearest' });
		const focused = document.activeElement;
		if (focused !== button && focused instanceof HTMLElement && grid?.contains(focused) && focused.hasAttribute('data-cursor-surface'))
			button.focus({ preventScroll: true });
	});
</script>

{#if cull.loaded && cull.entries.length === 0}
	{#if !cull.photos.length}
		<EmptyState title="No photos yet" icon={Images}>
			Run <code>pics importer</code> on the computer with the photos and choose this event there. They show up here as they are analysed.
		</EmptyState>
	{:else if cull.filters.length}
		<EmptyState title="Nothing here" icon={Images}>
			No photos match this filter.
			{#snippet action()}
				<Button variant="outline" onclick={() => cull.clearFilters()}>Show all photos</Button>
			{/snippet}
		</EmptyState>
	{:else}
		<EmptyState title="Every photo is in the trash" icon={Trash2}>
			You can restore them until the trash empties.
			{#snippet action()}
				<Button variant="outline" onclick={() => cull.toggleFilter('trash')}>Show photos in the trash</Button>
			{/snippet}
		</EmptyState>
	{/if}
{:else}
	<PhotoGrid bind:ref={grid}>
		{#each sections as section (section.kind === 'group' ? `g${section.burstId}` : section.kind === 'burst' ? `b${section.burstId}` : section.photo.id)}
			{#if section.kind === 'group'}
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