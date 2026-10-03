<script lang="ts">
	import { photoUrl, type SharePhoto } from './api';

	let { token, photos, onopen }: { token: string; photos: SharePhoto[]; onopen: (p: SharePhoto) => void } = $props();
</script>

<div class="results">
	{#each photos as p, i (p.token)}
		<button onclick={() => onopen(p)}>
			<img src={photoUrl(token, p.token, 'thumb')} alt="Photo {i + 1}" loading="lazy" />
		</button>
	{/each}
</div>

<style>
	.results {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
		gap: var(--space-2);
	}
	button {
		padding: 0;
		border: 0;
		background: var(--surface-2);
		border-radius: var(--radius);
		overflow: hidden;
		aspect-ratio: 3 / 2;
		cursor: pointer;
	}
	img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		display: block;
	}
</style>
