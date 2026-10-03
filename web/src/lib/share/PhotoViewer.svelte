<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Dialog from '$lib/ui/Dialog.svelte';
	import { photoUrl, type SharePhoto } from './api';

	let { token, photo = $bindable() }: { token: string; photo: SharePhoto | null } = $props();
	let open = $state(false);
	$effect(() => {
		open = photo !== null;
	});
	$effect(() => {
		if (!open) photo = null;
	});
</script>

<Dialog bind:open title="Your photo" wide>
	{#if photo}
		<img src={photoUrl(token, photo.token, 'view')} alt="Full view" />
	{/if}
	{#snippet actions()}
		<Button onclick={() => (open = false)}>Close</Button>
		{#if photo}<Button variant="primary" href={photoUrl(token, photo.token, 'download')} download>Download</Button>{/if}
	{/snippet}
</Dialog>

<style>
	img {
		width: 100%;
		border-radius: var(--radius);
		display: block;
	}
</style>
