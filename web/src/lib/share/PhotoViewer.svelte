<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { errorMessage } from '$lib/api/client';
	import { guard } from '$lib/guard.svelte';
	import { notify } from '$lib/toast';
	import { photoUrl, savePhoto, type SharePhoto } from './api';

	let { address, photo = $bindable() }: { address: string; photo: SharePhoto | null } = $props();
	const download = guard();

	async function save() {
		if (!photo || !download.press()) return;
		try {
			await savePhoto(address, photo.token);
		} catch (e) {
			notify('error', errorMessage(e)); // "Too many downloads — try again in about 12s."
		}
	}
</script>

<!-- Public page: only this viewer's own download, never the owner's export -->
<Dialog.Root open={photo !== null} onOpenChange={(o) => !o && (photo = null)}>
	<Dialog.Content class="dark bg-stage text-stage-foreground sm:max-w-3xl">
		<Dialog.Header><Dialog.Title>Your photo</Dialog.Title></Dialog.Header>
		{#if photo}
			<div class="h-[65dvh]"><PhotoImage src={photoUrl(address, photo.token, 'view')} alt="Full view" fit="contain" lazy={false} /></div>
		{/if}
		<Dialog.Footer>
			{#if photo}
				<Button size="lg" disabled={download.busy} aria-busy={download.busy} onclick={save}>
					<Download />Download
				</Button>
			{/if}
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
