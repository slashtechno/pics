<script lang="ts">
	import PhotoGrid from '$lib/components/PhotoGrid.svelte';
	import PhotoTile from '$lib/components/PhotoTile.svelte';
	import { photoUrl, type SharePhoto } from './api';

	let { token, photos, onopen }: { token: string; photos: SharePhoto[]; onopen: (p: SharePhoto) => void } = $props();
</script>

<PhotoGrid>
	{#each photos as p, i (p.token)}
		<PhotoTile src={photoUrl(token, p.token, 'thumb')} alt="Photo {i + 1}" onclick={() => onopen(p)} />
	{/each}
</PhotoGrid>
