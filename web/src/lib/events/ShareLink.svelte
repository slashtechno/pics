<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Copy from '@lucide/svelte/icons/copy';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import QRCode from 'qrcode';
	import Callout from '$lib/components/Callout.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { Input } from '$lib/components/ui/input';
	import { notify } from '$lib/toast';
	import type { EventOut } from './api';

	/** The share link with its copy button and QR code (small, and full-size in a dialog). */
	let { event, onrotate }: { event: EventOut; onrotate: () => void } = $props();

	let qr = $state('');
	let copied = $state(''); // the url just copied, so only its own button says so
	let showQr = $state(false);

	$effect(() => {
		QRCode.toDataURL(event.share_url, { width: 640, margin: 1 }).then((url) => (qr = url));
	});

	async function copy(url: string) {
		try {
			await navigator.clipboard.writeText(url);
		} catch {
			// navigator.clipboard is missing on plain-http origins such as a LAN address.
			notify('error', "Couldn't copy: select the link and copy it by hand");
			return;
		}
		copied = url;
		setTimeout(() => (copied = ''), 1500);
	}
</script>

{#if event.visibility === 'private'}<Callout tone="info">Private: the link shows nothing.</Callout>{/if}
<div class="flex gap-2">
	<Input readonly value={event.share_url} aria-label="Share link" class="font-mono text-xs" onfocus={(e) => e.currentTarget.select()} />
	<Button variant="outline" onclick={() => copy(event.share_url)}>
		{#if copied === event.share_url}<Check />Copied{:else}<Copy />Copy{/if}
	</Button>
</div>
{#if qr}
	<button
		class="w-36 cursor-zoom-in rounded-lg bg-white p-1 focus-ring"
		onclick={() => (showQr = true)}
		title="Show big, for people at the event"
	>
		<img src={qr} alt="QR code for the share link" class="block w-full [image-rendering:pixelated]" />
	</button>
{/if}
<div><Button variant="ghost" size="sm" onclick={onrotate}><RefreshCw />New random link…</Button></div>

<Dialog.Root bind:open={showQr}>
	<Dialog.Content class="sm:max-w-md">
		<Dialog.Header>
			<Dialog.Title>{event.name}</Dialog.Title>
			<Dialog.Description>Scan to find your photos</Dialog.Description>
		</Dialog.Header>
		<img src={qr} alt="QR code for the share link" class="w-full rounded-lg bg-white [image-rendering:pixelated]" />
	</Dialog.Content>
</Dialog.Root>
