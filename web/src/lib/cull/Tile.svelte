<script lang="ts">
	import Images from '@lucide/svelte/icons/images';
	import Share2 from '@lucide/svelte/icons/share-2';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import PhotoTile from '$lib/components/PhotoTile.svelte';
	import Pill from '$lib/components/Pill.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/format';
	import { thumbUrl } from './api';
	import type { Cull } from './cull.svelte';
	import DecisionBadge from './DecisionBadge.svelte';
	import { entryPhoto, type Entry } from './entries';
	import { exposureLabel, filesLabel, trashLabel } from './labels';

	let { entry, cull }: { entry: Entry; cull: Cull } = $props();
	const photo = $derived(entryPhoto(entry));
	const selected = $derived(cull.picking && cull.selection.has(photo.id));
	const cursor = $derived(cull.cursor === photo.id);
	// Roving tabindex: Tab visits one tile, and that tile's own buttons come with it.
	const tabindex = $derived(cull.tabStop === photo.id ? 0 : -1);

	/** Tabbing or arrowing onto a tile moves the cursor there. (A mouse click focuses too, but it must keep the anchor shift-click ranges grow from, so only keyboard focus counts.) */
	function follow(e: FocusEvent) {
		if (cull.cursor !== photo.id && (e.currentTarget as HTMLElement).matches(':focus-visible')) cull.goTo(photo.id);
	}

	/** The usual gestures: shift extends a range from the last plain click and moves the cursor to the clicked end
	 *  (so Shift+arrows carry on from it), cmd/ctrl toggles one photo, a plain click moves the cursor (or, in pick mode, toggles — which is what a touch screen gets). */
	function onTileClick(e: MouseEvent) {
		if (e.shiftKey) cull.extendSelection(() => cull.goTo(photo.id));
		else if (e.metaKey || e.ctrlKey || cull.picking) cull.pickEntry(entry);
		else if ((e as PointerEvent).pointerType === 'touch') open(); // a finger has no double-click
		else cull.goTo(photo.id);
	}
	const details = $derived(
		[
			filesLabel(photo),
			photo.files.some((f) => f.state === 'pending') && 'Uploading',
			photo.face_count > 0 && plural(photo.face_count, 'face'),
			...photo.numbers.map((n) => `#${n}`),
			exposureLabel(photo),
			trashLabel(photo)
		].filter(Boolean)
	);
	const open = () => {
		cull.goTo(photo.id);
		cull.openLoupe();
	};
</script>

<PhotoTile
	src={thumbUrl(photo.id, photo.preview_rev)}
	alt={photo.stem}
	fit="contain"
	{selected}
	{cursor}
	selectable={cull.picking}
	photoId={photo.id}
	{tabindex}
	onfocus={follow}
	dimmed={photo.decision === 'reject'}
	stacked={entry.kind === 'burst'}
	onclick={onTileClick}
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
				<Button variant="outline" size="xs" class="rounded-full" {tabindex} onclick={() => cull.toggleBurstAt(entry.burstId, photo.id)}>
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
