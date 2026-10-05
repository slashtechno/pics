<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { guard } from '$lib/guard.svelte';
	import { photoUrl, type SharePhoto } from './api';

	let { token, photo = $bindable() }: { token: string; photo: SharePhoto | null } = $props();
	const download = guard();
</script>

<!-- Public page: only this viewer's own download, never the owner's export -->
<Dialog.Root open={photo !== null} onOpenChange={(o) => !o && (photo = null)}>
	<Dialog.Content class="dark bg-stage text-stage-foreground sm:max-w-3xl">
		<Dialog.Header><Dialog.Title>Your photo</Dialog.Title></Dialog.Header>
		{#if photo}
			<div class="h-[65dvh]"><PhotoImage src={photoUrl(token, photo.token, 'view')} alt="Full view" fit="contain" lazy={false} /></div>
		{/if}
		<Dialog.Footer>
			{#if photo}
				<Button
					href={photoUrl(token, photo.token, 'download')}
					download
					size="lg"
					aria-busy={download.busy}
					onclick={(e) => !download.press() && e.preventDefault()}
					><Download />Download</Button
				>
			{/if}
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
