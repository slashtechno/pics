<script lang="ts">
	import Images from '@lucide/svelte/icons/images';
	import Share2 from '@lucide/svelte/icons/share-2';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import DecisionBadge from '$lib/components/DecisionBadge.svelte';
	import PhotoTile from '$lib/components/PhotoTile.svelte';
	import Pill from '$lib/components/Pill.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import { thumbUrl } from './api';
	import type { Cull } from './cull.svelte';
	import type { Entry } from './entries';
	import { entryPhoto } from './entries';
	import { isGone, isInTrash } from './labels';
	let { entry, cull }: { entry: Entry; cull: Cull } = $props();
	const photo = $derived(entryPhoto(entry));
	const selected = $derived(cull.picking ? cull.selection.has(photo.id) : cull.cursor === photo.id);

	/** The usual gestures: shift extends a range from the last plain click, cmd/ctrl toggles one photo,
	 *  a plain click moves the cursor (or, in pick mode, toggles — which is what a touch screen gets). */
	function onTileClick(e: MouseEvent) {
		if (e.shiftKey) cull.extendTo(photo.id);
		else if (e.metaKey || e.ctrlKey) cull.pick(photo.id);
		else if (cull.picking) cull.pick(photo.id);
		else {
			cull.cursor = photo.id;
			cull.anchor = photo.id;
		}
	}
	const details = $derived(
		[
			photo.files.some((f) => f.state === 'pending') && 'Uploading',
			photo.face_count > 0 && `${photo.face_count} ${photo.face_count === 1 ? 'face' : 'faces'}`,
			...photo.numbers.map((n) => `#${n}`),
			photo.exposure !== 'ok' && (photo.exposure === 'under' ? 'Dark' : 'Bright'),
			isGone(photo) ? 'Deleted' : isInTrash(photo) && 'In trash'
		].filter(Boolean)
	);
	let el = $state<HTMLElement>();

	$effect(() => {
		if (selected) el?.scrollIntoView({ block: 'nearest' });
	});

	const open = () => {
		if (cull.picking) return; // picking stays on the wall: the loupe would hide what's in the set
		(cull.cursor = photo.id), (cull.loupe = true);
	};
</script>

<PhotoTile
	bind:ref={el}
	src={thumbUrl(photo.id)}
	alt={photo.stem}
	fit="contain"
	{selected}
	dimmed={photo.decision === 'reject'}
	stacked={entry.kind === 'burst'}
	onclick={(e) => onTileClick(e)}
	ondblclick={open}
	onopen={open}
>
	{#snippet badges()}
		{#if photo.decision !== 'undecided'}<DecisionBadge decision={photo.decision} overlay />{/if}
		{#if cull.stagedShared?.has(photo.id)}
			<Pill overlay dot="bg-shared" class="opacity-75">staged</Pill>
		{:else if photo.shared}<Pill overlay dot="bg-shared"><Share2 class="size-3" />Shared</Pill>{/if}
		{#if cull.coverPhotoId === photo.id}<Pill overlay><Images class="size-3" />Cover</Pill>{/if}
	{/snippet}
	{#snippet corner()}
		{#if photo.rating > 0}<Pill overlay class="px-1.5"><StarRating value={photo.rating} /></Pill>{/if}
	{/snippet}
	{#snippet footer()}
		<div class="flex items-center justify-between gap-1 text-xs">
			<span class="truncate font-mono text-muted-foreground">{photo.stem}</span>
		{#if entry.kind === 'burst'}
			<Button variant="outline" size="xs" class="rounded-full" onclick={() => cull.toggleBurst(entry.burstId)}>
				Burst · {entry.frames.length}<ChevronRight />
			</Button>
		{:else if entry.kind === 'frame'}
			<!-- The group box carries the single collapse control; the tile only says which frame this is. -->
			<span class="rounded-full bg-muted px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground">
				{entry.index + 1}/{entry.count}{photo.burst_best ? ' · sharpest' : ''}
			</span>
		{/if}
		</div>
		{#if details.length}<p class="truncate text-[11px] text-muted-foreground">{details.join(' · ')}</p>{/if}
	{/snippet}
</PhotoTile>
