<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Copy from '@lucide/svelte/icons/copy';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Share2 from '@lucide/svelte/icons/share-2';
	import QRCode from 'qrcode';
	import Callout from '$lib/components/Callout.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import SettingSwitch from '$lib/components/SettingSwitch.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { Input } from '$lib/components/ui/input';
	import { Separator } from '$lib/components/ui/separator';
	import * as Sheet from '$lib/components/ui/sheet';
	import { errorMessage } from '$lib/api/client';
	import { notify } from '$lib/toast';
	import { rotateLink, updateEvent, type EventOut } from './api';

	let { event = $bindable(), sharedCount, total }: { event: EventOut; sharedCount: number; total: number } = $props();

	let qr = $state('');
	let copied = $state(false);
	let confirmRotate = $state(false);
	let showQr = $state(false);

	$effect(() => {
		QRCode.toDataURL(event.share_url, { width: 640, margin: 1 }).then((url) => (qr = url));
	});

	/** Saves one setting. Returns false on failure so the switch flips back. */
	async function save(
		patch: Partial<Pick<EventOut, 'link_active' | 'watermark' | 'gallery' | 'reduce_downloads' | 'hidden_mark'>>
	) {
		try {
			event = await updateEvent(event.id, patch);
			return true;
		} catch (e) {
			notify('error', errorMessage(e));
			return false;
		}
	}

	async function rotate() {
		confirmRotate = false;
		try {
			event = await rotateLink(event.id);
			notify('success', 'New share link made. The old one no longer works.');
		} catch (e) {
			notify('error', errorMessage(e));
		}
	}

	async function copy() {
		await navigator.clipboard.writeText(event.share_url);
		copied = true;
		setTimeout(() => (copied = false), 1500);
	}
</script>

<Sheet.Root>
	<Sheet.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="outline">
				<Share2 />Share
				{#if event.link_active}<span class="size-1.5 rounded-full bg-shared" title="Link is on"></span>{/if}
			</Button>
		{/snippet}
	</Sheet.Trigger>
	<Sheet.Content side="right" class="data-[side=right]:w-full sm:max-w-md">
		<Sheet.Header>
			<Sheet.Title>Sharing</Sheet.Title>
			<Sheet.Description>
				<b class="text-foreground">{sharedCount}</b> of {total} photos shared. Strangers only ever see shared photos.
			</Sheet.Description>
		</Sheet.Header>
		<div class="grid content-start gap-4 overflow-y-auto px-4 pb-4">
			<SettingSwitch bind:checked={event.link_active} label="Share link on" onchange={(v) => save({ link_active: v })} />
			<SettingSwitch
				bind:checked={event.gallery}
				label="Gallery"
				hint="Guests can browse all shared photos, e.g. if their face isn't in them."
				onchange={(v) => save({ gallery: v })}
			/>
			<SettingSwitch
				bind:checked={event.reduce_downloads}
				label="Smaller downloads (recommended)"
				hint="Guests get a 2400px copy; you keep the originals."
				onchange={(v) => save({ reduce_downloads: v })}
			/>
			<SettingSwitch
				bind:checked={event.watermark}
				label="Watermark downloads"
				hint="Stamps your watermark text (settings page) on every download, bottom-right. Visible in the copy; removable only with an editor."
				onchange={(v) => save({ watermark: v })}
			/>
			<SettingSwitch
				bind:checked={event.hidden_mark}
				label="Hidden ownership mark"
				hint="Embeds this event's fingerprint in every download — invisible, but readable with `pics verify <file>` even after someone re-uploads it to social media (which strips EXIF). Survives recompression and resizing; not screenshots or crops."
				onchange={(v) => save({ hidden_mark: v })}
			/>
			<Callout tone="info">
				What a guest download carries: camera metadata (GPS, serials, dates) is <b>stripped</b>;
				the Artist name on the settings page, if set, is written as its EXIF © tag; this event's
				watermark and hidden mark if they're on. On-screen views (thumbs, gallery) are stripped
				copies without the Artist tag or marks.
			</Callout>
			<Separator />
			{#if !event.link_active}<Callout tone="info">The link is off: it shows nothing until you turn it on.</Callout>{/if}
			<div class="flex gap-2">
				<Input readonly value={event.share_url} aria-label="Share link" class="font-mono text-xs" onfocus={(e) => e.currentTarget.select()} />
				<Button variant="outline" onclick={copy}>{#if copied}<Check />Copied{:else}<Copy />Copy{/if}</Button>
			</div>
			{#if qr}
				<button
					class="w-36 cursor-zoom-in rounded-lg bg-white p-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
					onclick={() => (showQr = true)}
					title="Show big, for people at the event"
				>
					<img src={qr} alt="QR code for the share link" class="block w-full [image-rendering:pixelated]" />
				</button>
			{/if}
			<div><Button variant="ghost" size="sm" onclick={() => (confirmRotate = true)}><RefreshCw />New link…</Button></div>
		</div>
	</Sheet.Content>
</Sheet.Root>

<ConfirmDialog bind:open={confirmRotate} title="Make a new share link?" confirmLabel="Make new link" destructive onconfirm={rotate}>
	<p>The current link and QR code stop working immediately. Anyone you gave them to will need the new one.</p>
</ConfirmDialog>

<Dialog.Root bind:open={showQr}>
	<Dialog.Content class="sm:max-w-md">
		<Dialog.Header>
			<Dialog.Title>{event.name}</Dialog.Title>
			<Dialog.Description>Scan to find your photos</Dialog.Description>
		</Dialog.Header>
		<img src={qr} alt="QR code for the share link" class="w-full rounded-lg bg-white [image-rendering:pixelated]" />
	</Dialog.Content>
</Dialog.Root>
