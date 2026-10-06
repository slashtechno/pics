<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Download from '@lucide/svelte/icons/download';
	import LinkIcon from '@lucide/svelte/icons/link';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { errorMessage } from '$lib/api/client';
	import { copyText } from '$lib/clipboard';
	import { guard } from '$lib/guard.svelte';
	import { notify } from '$lib/toast';
	import { photoUrl, savePhoto, type SharePhoto } from './api';

	// `linkable`: the event has a gallery, which is what a link to one photo opens it from (SharePage.svelte).
	let { address, photo = $bindable(), linkable }: { address: string; photo: SharePhoto | null; linkable: boolean } = $props();
	const download = guard();
	let copied = $state(false);

	async function copyLink() {
		if (!photo) return;
		const url = new URL(location.href);
		url.search = `?photo=${photo.id}`;
		if (!(await copyText(url.href))) return;
		copied = true;
		setTimeout(() => (copied = false), 1500);
	}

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
		<Dialog.Header><Dialog.Title>{photo?.stem ?? 'Photo'}</Dialog.Title></Dialog.Header>
		{#if photo}
			<div class="h-[65dvh]"><PhotoImage src={photoUrl(address, photo.token, 'view')} alt="Full view" fit="contain" lazy={false} /></div>
		{/if}
		<Dialog.Footer>
			{#if photo}
				{#if linkable}
					<Button size="lg" variant="outline" onclick={copyLink}>
						{#if copied}<Check />Copied{:else}<LinkIcon />Copy link{/if}
					</Button>
				{/if}
				<Button size="lg" disabled={download.busy} aria-busy={download.busy} onclick={save}>
					<Download />Download
				</Button>
			{/if}
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
