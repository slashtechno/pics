<script lang="ts">
	import Button from '$lib/ui/Button.svelte';

	let { busy, onsearch }: { busy: boolean; onsearch: (selfie: File) => void } = $props();
	let camera: HTMLInputElement;
	let upload: HTMLInputElement;

	function picked(e: Event) {
		const file = (e.currentTarget as HTMLInputElement).files?.[0];
		if (file) onsearch(file);
		(e.currentTarget as HTMLInputElement).value = '';
	}
</script>

<div class="selfie">
	<input bind:this={camera} type="file" accept="image/*" capture="user" hidden onchange={picked} />
	<input bind:this={upload} type="file" accept="image/*" hidden onchange={picked} />
	<Button variant="primary" size="lg" disabled={busy} onclick={() => camera.click()}>📷 Take a selfie</Button>
	<Button variant="ghost" size="sm" disabled={busy} onclick={() => upload.click()}>or choose a photo of yourself</Button>
	<p class="muted small">Your selfie is only used for this search. It isn't saved.</p>
</div>

<style>
	.selfie {
		display: grid;
		gap: var(--space-2);
		justify-items: center;
		text-align: center;
	}
	.small {
		font-size: var(--text-sm);
		margin: 0;
	}
</style>
