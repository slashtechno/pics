<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Download from '@lucide/svelte/icons/download';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import LinkIcon from '@lucide/svelte/icons/link';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { errorMessage } from '$lib/api/client';
	import { copyText } from '$lib/clipboard';
	import { guard } from '$lib/guard.svelte';
	import { notify } from '$lib/toast';
	import { ViewerHistory } from '$lib/viewer/history';
	import { preload } from '$lib/viewer/preload';
	import { swipe } from '$lib/viewer/swipe';
	import { photoUrl, savePhoto, type SharePhoto } from './api';

	// `linkable`: the event has a gallery, which is what a link to one photo opens it from (SharePage.svelte).
	// `photos` is the list the photo was opened from (the search results, or the whole gallery): what ‹ › and the arrow keys walk.
	let {
		address,
		photo = $bindable(),
		photos,
		linkable
	}: { address: string; photo: SharePhoto | null; photos: SharePhoto[]; linkable: boolean } = $props();
	const index = $derived(photo ? photos.findIndex((p) => p.token === photo!.token) : -1);
	const neighbour = (delta: -1 | 1) => (index < 0 ? undefined : photos[index + delta]);

	function go(delta: -1 | 1) {
		photo = neighbour(delta) ?? photo;
	}

	// Back closes the viewer; for a gallery event the address carries the photo, so a copied URL opens it.
	const viewerHistory = new ViewerHistory(() => (photo = null));
	$effect(() => {
		if (photo) viewerHistory.show(linkable ? `?photo=${photo.id}` : undefined);
		else viewerHistory.hide();
	});
	$effect(() => preload([neighbour(-1), neighbour(1)].map((p) => p && photoUrl(address, p.token, 'view'))));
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

<svelte:window
	onpopstate={() => viewerHistory.popped()}
	onkeydown={(e) => {
		// Two keys and no help dialog, so no binding table (that's `cull/keyboard.ts`); Esc and focus belong to the Dialog.
		if (!photo || e.altKey || e.ctrlKey || e.metaKey) return;
		if (e.key === 'ArrowLeft') go(-1);
		else if (e.key === 'ArrowRight') go(1);
	}}
/>

<!-- Public page: only this viewer's own download, never the owner's export -->
<Dialog.Root open={photo !== null} onOpenChange={(o) => !o && (photo = null)}>
	<Dialog.Content class="dark bg-stage text-stage-foreground sm:max-w-3xl">
		<Dialog.Header><Dialog.Title>{photo?.stem ?? 'Photo'}</Dialog.Title></Dialog.Header>
		{#if photo}
			<div class="relative h-[65dvh]" use:swipe={{ onswipe: go }}>
				<PhotoImage src={photoUrl(address, photo.token, 'view')} alt="Full view" fit="contain" lazy={false} />
				{#each [-1, 1] as const as dir (dir)}
					{#if neighbour(dir)}
						<Button
							variant="ghost"
							size="icon-lg"
							aria-label={dir < 0 ? 'Previous photo' : 'Next photo'}
							class="absolute top-1/2 -translate-y-1/2 rounded-full bg-black/40 text-white hover:bg-black/60 {dir < 0 ? 'left-1' : 'right-1'}"
							onclick={() => go(dir)}
						>
							{#if dir < 0}<ChevronLeft />{:else}<ChevronRight />{/if}
						</Button>
					{/if}
				{/each}
			</div>
			{#if photos.length > 1}<p class="text-center text-xs text-muted-foreground" aria-live="polite">{index + 1} of {photos.length}</p>{/if}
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
