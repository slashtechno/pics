<script lang="ts">
	import Images from '@lucide/svelte/icons/images';
	import Smile from '@lucide/svelte/icons/smile';
	import Star from '@lucide/svelte/icons/star';
	import DecisionBadge from '$lib/components/DecisionBadge.svelte';
	import Pill from '$lib/components/Pill.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import type { PhotoOut } from './api';
	import { isGone, isInTrash } from './labels';

	// Everything known about one photo, for the loupe header.
	let { photo, stagedShared, cover = false }: { photo: PhotoOut; stagedShared?: Map<number, boolean>; cover?: boolean } =
		$props();
</script>

<div class="flex flex-wrap items-center gap-1.5">
	<DecisionBadge decision={photo.decision} full />
	{#if stagedShared?.has(photo.id)}<Pill dot="bg-shared">Share change staged</Pill>
	{:else if photo.shared}<Pill dot="bg-shared">Shared</Pill>{/if}
	{#if cover}<Pill><Images class="size-3" />Event cover</Pill>{/if}
	{#if isGone(photo)}<Pill>Deleted</Pill>{:else if isInTrash(photo)}<Pill>In trash</Pill>{/if}
	{#if photo.exposure !== 'ok'}<Pill>{photo.exposure === 'under' ? 'Dark' : 'Bright'}</Pill>{/if}
	{#if photo.camera_rating > 0}<Pill><Star class="size-3 fill-star text-star" />Camera {photo.camera_rating}</Pill>{/if}
	{#if photo.face_count > 0}<Pill><Smile class="size-3" />{photo.face_count}</Pill>{/if}
	{#each photo.numbers as n (n)}<Pill>#{n}</Pill>{/each}
	<StarRating value={photo.rating} />
</div>
