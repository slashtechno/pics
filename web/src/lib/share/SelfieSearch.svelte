<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import Upload from '@lucide/svelte/icons/upload';
	import FileDropzone from '$lib/components/FileDropzone.svelte';
	import { Button } from '$lib/components/ui/button';

	let { busy, onsearch }: { busy: boolean; onsearch: (selfie: File) => void } = $props();
	let camera: HTMLInputElement;

	function picked(e: Event) {
		const file = (e.currentTarget as HTMLInputElement).files?.[0];
		if (file) onsearch(file);
		(e.currentTarget as HTMLInputElement).value = '';
	}
</script>

<div class="grid gap-3">
	<input bind:this={camera} type="file" accept="image/*" capture="user" hidden onchange={picked} />
	<Button size="lg" disabled={busy} onclick={() => camera.click()}><Camera />Take a selfie</Button>
	<FileDropzone accept="image/*" {busy} onfile={onsearch}>
		<Upload class="size-5" />
		<span>Or choose a photo of yourself</span>
	</FileDropzone>
	<p class="text-center text-xs text-muted-foreground">Your selfie is only used for this search. It isn't saved.</p>
</div>
