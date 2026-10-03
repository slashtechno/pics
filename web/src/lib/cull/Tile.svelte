<script lang="ts">
	import type { Cull } from './cull.svelte';
	import type { Entry } from './entries';
	import { entryPhoto } from './entries';
	import PhotoBadges from './PhotoBadges.svelte';
	import Thumb from './Thumb.svelte';

	let { entry, cull }: { entry: Entry; cull: Cull } = $props();
	const photo = $derived(entryPhoto(entry));
	const selected = $derived(cull.cursor === photo.id);
	let el: HTMLElement;

	$effect(() => {
		if (selected) el.scrollIntoView({ block: 'nearest' });
	});
</script>

<div
	bind:this={el}
	class="tile"
	class:stack={entry.kind === 'burst'}
	class:frame={entry.kind === 'frame'}
	role="gridcell"
	tabindex="-1"
	aria-selected={selected}
	onclick={() => (cull.cursor = photo.id)}
	ondblclick={() => ((cull.cursor = photo.id), (cull.loupe = true))}
	onkeydown={() => {}}
>
	<Thumb {photo} {selected} />
	<div class="meta">
		<span class="name">{photo.stem}</span>
		{#if entry.kind === 'burst'}
			<button class="burst" onclick={(e) => (e.stopPropagation(), cull.toggleBurst(entry.burstId))}>
				Burst · {entry.frames.length} ▸
			</button>
		{:else if entry.kind === 'frame'}
			<button class="burst" onclick={(e) => (e.stopPropagation(), cull.toggleBurst(entry.burstId))}>
				{entry.index + 1}/{entry.count}{photo.burst_best ? ' · sharpest' : ''} ◂
			</button>
		{/if}
	</div>
	<PhotoBadges {photo} />
</div>

<style>
	.tile {
		display: grid;
		gap: var(--space-1);
		padding: var(--space-2);
		border-radius: var(--radius-lg);
		cursor: pointer;
		user-select: none;
		align-content: start;
	}
	.tile:hover {
		background: var(--surface-2);
	}
	.tile[aria-selected='true'] {
		background: color-mix(in srgb, var(--accent) 12%, transparent);
	}
	/* A collapsed burst looks like a small pile of prints */
	.stack :global(.thumb) {
		box-shadow:
			4px -4px 0 -1px var(--surface),
			4px -4px 0 0 var(--border),
			8px -8px 0 -1px var(--surface),
			8px -8px 0 0 var(--border);
	}
	.frame {
		background: color-mix(in srgb, var(--d-keep_raw) 6%, transparent);
	}
	.meta {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: var(--space-1);
		font-size: var(--text-sm);
	}
	.name {
		font-family: var(--mono);
		font-size: 0.75rem;
		color: var(--muted);
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.burst {
		border: 1px solid var(--border);
		background: var(--surface);
		border-radius: 999px;
		font-size: 0.72rem;
		padding: 0 8px;
		cursor: pointer;
		white-space: nowrap;
	}
</style>
