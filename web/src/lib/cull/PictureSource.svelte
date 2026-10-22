<script lang="ts">
	import type { PhotoOut } from './api';

	let { photo }: { photo: PhotoOut } = $props();
	// Which file the picture on screen (fitted and zoomed alike) comes from; the server has one rule for it.
	const label = $derived(
		photo.preview_source === 'camera_jpeg' ? 'Camera JPEG' : photo.preview_source === 'raw_embedded' ? 'Embedded in RAW' : null
	);
</script>

{#if label}<span class="text-xs text-muted-foreground" title="The file this picture is made from">{label}</span>{/if}
