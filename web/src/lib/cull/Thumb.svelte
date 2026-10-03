<script lang="ts">
	import { thumbUrl } from './api';
	import type { PhotoOut } from './api';
	import { DECISIONS } from './labels';

	// The image part of a tile: dims rejected photos and outlines by decision.
	let { photo, selected = false }: { photo: PhotoOut; selected?: boolean } = $props();
</script>

<div class="thumb" class:selected class:rejected={photo.decision === 'reject'} style:--c={DECISIONS[photo.decision].color}>
	<img src={thumbUrl(photo.id)} alt={photo.stem} loading="lazy" draggable="false" />
</div>

<style>
	.thumb {
		aspect-ratio: 3 / 2;
		border-radius: var(--radius);
		overflow: hidden;
		background: var(--surface-2);
		outline: 2px solid transparent;
		outline-offset: 2px;
		border-bottom: 3px solid var(--c);
	}
	img {
		width: 100%;
		height: 100%;
		object-fit: contain;
		display: block;
	}
	.rejected img {
		opacity: 0.35;
		filter: grayscale(1);
	}
	.selected {
		outline-color: var(--accent);
	}
</style>
