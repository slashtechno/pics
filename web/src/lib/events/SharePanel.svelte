<script lang="ts">
	import QRCode from 'qrcode';
	import { errorMessage } from '$lib/api/client';
	import Button from '$lib/ui/Button.svelte';
	import Card from '$lib/ui/Card.svelte';
	import Dialog from '$lib/ui/Dialog.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Toggle from '$lib/ui/Toggle.svelte';
	import { rotateLink, updateEvent, type EventOut } from './api';

	let { event = $bindable(), sharedCount, total }: { event: EventOut; sharedCount: number; total: number } = $props();

	let qr = $state('');
	let error = $state('');
	let copied = $state(false);
	let confirmRotate = $state(false);
	let showQr = $state(false);

	$effect(() => {
		QRCode.toDataURL(event.share_url, { width: 640, margin: 1 }).then((url) => (qr = url));
	});

	async function save(patch: Partial<Pick<EventOut, 'link_active' | 'watermark' | 'gallery' | 'reduce_downloads'>>) {
		error = '';
		try {
			event = await updateEvent(event.id, patch);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function rotate() {
		confirmRotate = false;
		try {
			event = await rotateLink(event.id);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function copy() {
		await navigator.clipboard.writeText(event.share_url);
		copied = true;
		setTimeout(() => (copied = false), 1500);
	}
</script>

<Card title="Sharing">
	<p class="summary"><b>{sharedCount}</b> of {total} photos shared. Strangers only ever see shared photos.</p>
	<Toggle checked={event.link_active} label="Share link on" onchange={(v) => save({ link_active: v })} />
	<Toggle
		checked={event.gallery}
		label="Gallery"
		hint="Guests can browse all shared photos, e.g. if their face isn't in them."
		onchange={(v) => save({ gallery: v })}
	/>
	<Toggle
		checked={event.reduce_downloads}
		label="Smaller downloads (recommended)"
		hint="Guests get a 2400px copy; you keep the originals."
		onchange={(v) => save({ reduce_downloads: v })}
	/>
	<Toggle checked={event.watermark} label="Watermark downloads" onchange={(v) => save({ watermark: v })} />
	<a class="small" href="/api/watermark.png" download>Download watermark (for RapidRAW etc.)</a>
	<div class="url">
		<input readonly value={event.share_url} aria-label="Share link" onfocus={(e) => e.currentTarget.select()} />
		<Button size="sm" onclick={copy}>{copied ? 'Copied' : 'Copy'}</Button>
	</div>
	{#if qr}
		<button class="qr" onclick={() => (showQr = true)} title="Show big, for people at the event">
			<img src={qr} alt="QR code for the share link" />
		</button>
	{/if}
	{#if !event.link_active}<Notice tone="info">The link is off: it shows nothing until you turn it on.</Notice>{/if}
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	<div><Button size="sm" variant="ghost" onclick={() => (confirmRotate = true)}>New link…</Button></div>
</Card>

<Dialog bind:open={confirmRotate} title="Make a new share link?">
	<p>The current link and QR code stop working immediately. Anyone you gave them to will need the new one.</p>
	{#snippet actions()}
		<Button onclick={() => (confirmRotate = false)}>Cancel</Button>
		<Button variant="danger" onclick={rotate}>Make new link</Button>
	{/snippet}
</Dialog>

<Dialog bind:open={showQr} title={event.name} wide>
	<img class="big" src={qr} alt="QR code for the share link" />
	<p class="muted">Scan to find your photos</p>
</Dialog>

<style>
	.summary {
		margin: 0;
	}
	.small {
		font-size: var(--text-sm);
	}
	.url {
		display: flex;
		gap: var(--space-2);
	}
	.url input {
		flex: 1;
		min-width: 0;
		padding: 4px 8px;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface-2);
		font-family: var(--mono);
		font-size: 0.75rem;
	}
	.qr {
		border: 0;
		padding: 0;
		background: #fff;
		border-radius: var(--radius);
		cursor: zoom-in;
		width: 140px;
	}
	.qr img,
	.big {
		width: 100%;
		display: block;
		image-rendering: pixelated;
	}
	.big {
		background: #fff;
		border-radius: var(--radius);
	}
</style>
