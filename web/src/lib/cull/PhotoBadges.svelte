<script lang="ts">
	import Badge from '$lib/ui/Badge.svelte';
	import type { PhotoOut } from './api';
	import { DECISIONS, isGone, isInTrash } from './labels';
	import Stars from './Stars.svelte';

	let { photo, full = false }: { photo: PhotoOut; full?: boolean } = $props();
	const d = $derived(DECISIONS[photo.decision]);
</script>

<div class="badges">
	{#if photo.decision !== 'undecided' || full}<Badge color={d.color} solid>{full ? d.label : d.short}</Badge>{/if}
	{#if photo.shared}<Badge color="var(--shared)" solid>Shared</Badge>{/if}
	{#if isGone(photo)}<Badge color="var(--muted)">Deleted</Badge>{:else if isInTrash(photo)}<Badge color="var(--muted)">In trash</Badge>{/if}
	{#if photo.exposure !== 'ok'}<Badge color="var(--warn)">{photo.exposure === 'under' ? 'Dark' : 'Bright'}</Badge>{/if}
	{#if photo.camera_rating > 0 && full}<Badge color="#c78f00">Camera ★{photo.camera_rating}</Badge>{/if}
	{#if photo.face_count > 0}<Badge>☺ {photo.face_count}</Badge>{/if}
	{#each photo.numbers as n (n)}<Badge>#{n}</Badge>{/each}
	<Stars rating={photo.rating} />
</div>

<style>
	.badges {
		display: flex;
		flex-wrap: wrap;
		gap: 3px;
		align-items: center;
	}
</style>
