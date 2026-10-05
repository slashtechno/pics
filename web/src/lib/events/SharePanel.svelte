<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Dices from '@lucide/svelte/icons/dices';
	import X from '@lucide/svelte/icons/x';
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
	import * as RadioGroup from '$lib/components/ui/radio-group';
	import { Separator } from '$lib/components/ui/separator';
	import * as Sheet from '$lib/components/ui/sheet';
	import { errorMessage } from '$lib/api/client';
	import { notify } from '$lib/toast';
	import { rotateLink, updateEvent, type EventOut, type EventPatch } from './api';
	import { profile, type ProfileOut } from '$lib/share/api';

	let { event = $bindable(), sharedCount, total }: { event: EventOut; sharedCount: number; total: number } = $props();

	let qr = $state('');
	let copied = $state(''); // the url just copied, so only its own button says so
	let confirmRotate = $state(false);
	let showQr = $state(false);
	let editSlug = $state('');
	let newAlias = $state('');
	const aliasList = $derived(event.slug_aliases.split(',').filter(Boolean));

	/** An unguessable link name, same idea as the share token: for when the owner doesn't want to
	 *  think of a name and doesn't want to be guessed either. 8 letters/digits ≖ 40 bits. */
	const randomName = () =>
		Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => 'abcdefghjkmnpqrstuvwxyz23456789'[b % 31]).join('');
	let who = $state<ProfileOut | null>(null);

	$effect(() => {
		editSlug = event.slug ?? '';
		profile().then((a) => (who = a), () => (who = null));
	});

	const VISIBILITIES = [
		{ value: 'private', label: 'Private', hint: 'nothing is public' },
		{ value: 'link', label: 'Link only', hint: 'with the link' },
		{ value: 'discoverable', label: 'Discoverable', hint: 'also on the home page' }
	] as const;

	$effect(() => {
		QRCode.toDataURL(event.share_url, { width: 640, margin: 1 }).then((url) => (qr = url));
	});

	/** Saves one setting. Returns false on failure so the switch flips back. */
	async function save(patch: Partial<Pick<EventPatch, 'visibility' | 'watermark' | 'watermark_website' | 'watermark_instagram' | 'gallery' | 'reduce_downloads' | 'hidden_mark' | 'slug' | 'slug_aliases'>>) {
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

	async function copy(url: string) {
		await navigator.clipboard.writeText(url);
		copied = url;
		setTimeout(() => (copied = ''), 1500);
	}
</script>

<Sheet.Root>
	<Sheet.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="outline">
				<Share2 />Share
				{#if event.visibility !== 'private'}<span class="size-1.5 rounded-full bg-shared" title="{event.visibility}"></span>{/if}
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
			<div role="radiogroup" aria-label="Who can see this event" class="grid grid-cols-3 gap-1 rounded-lg border p-1">
				{#each VISIBILITIES as vis (vis.value)}
					<button
						type="button"
						role="radio"
						aria-checked={event.visibility === vis.value}
						class="flex cursor-pointer flex-col items-center gap-0.5 rounded-md px-2 py-2 text-center text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50 aria-checked:bg-foreground/90 aria-checked:text-background"
						onclick={() => save({ visibility: vis.value })}
					>
						<span class="font-medium">{vis.label}</span>
						<span class="text-muted-foreground aria-checked:text-background/70">{vis.hint}</span>
					</button>
				{/each}
			</div>
			{#if event.visibility !== 'private'}
				<div class="grid gap-2">
					<div class="flex items-center gap-1.5">
						<span class="font-mono text-xs text-muted-foreground">/e/</span>
						<Input
							bind:value={editSlug}
							placeholder="championship-2026"
							aria-label="Event link name"
							class="font-mono text-xs"
							title="A name you choose for the link: /e/<name>. It's guessable, unlike the random link — leave it empty to hand out the random link only."
							onchange={() => save({ slug: editSlug })}
						/>
						<Button
							variant="outline"
							size="sm"
							title="A random, unguessable name, like the share link itself"
							onclick={() => (editSlug = randomName(), save({ slug: editSlug }))}
						><Dices />Random</Button>
					</div>
					<p class="text-xs text-muted-foreground">
						{#if event.slug}
							Guests reach it at the name above; the random link below keeps working too.
						{:else}
							No name yet: guests get the random link below. A name gives them something they can
							say out loud — but it can be guessed, unlike the random link.
						{/if}
					</p>
					<div class="flex flex-wrap items-center gap-1.5">
						{#each aliasList as a (a)}
							<button
								type="button"
								class="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs text-muted-foreground hover:border-destructive/50 hover:text-foreground"
								title="Remove {a}"
								onclick={() => save({ slug_aliases: aliasList.filter((x) => x !== a).join(',') })}
							>{a}<X class="size-3" /></button>
						{/each}
						<Input
							bind:value={newAlias}
							placeholder="old link that keeps working…"
							aria-label="Add an old link that keeps working"
							class="h-7 w-40 font-mono text-xs"
							onchange={() => (newAlias = newAlias.trim().toLowerCase()) || save({ slug_aliases: [...aliasList, newAlias].join(',') })}
						/>
					</div>
				</div>
			{/if}
			<SettingSwitch
				bind:checked={event.gallery}
				label="Gallery"
				hint="Guests can browse all shared photos, e.g. if their face isn't in them."
				onchange={(v) => save({ gallery: v })}
			/>
			<SettingSwitch
				bind:checked={event.reduce_downloads}
				label="Smaller downloads (recommended)"
				hint="Guests get a 2400px copy; off gives them the full-size file (quality 95). Metadata, © tag, watermark and mark are the same either way."
				onchange={(v) => save({ reduce_downloads: v })}
			/>
			<SettingSwitch
				bind:checked={event.watermark}
				label="Watermark downloads"
				hint="Stamps your identity in the photo's corner. Choose which lines below; set the values on the settings page."
				onchange={(v) => save({ watermark: v })}
			/>
			{#if event.watermark}
				<div class="-mt-2 ml-6 grid gap-1.5 border-l pl-4">
					<SettingSwitch
						bind:checked={event.watermark_website}
						label="Website"
						hint={who?.website ? who.website.display : 'Set a website on the settings page'}
						onchange={(v) => save({ watermark_website: v })}
					/>
					<SettingSwitch
						bind:checked={event.watermark_instagram}
						label="Instagram"
						hint={who?.instagram ? who.instagram.display : 'Set an Instagram handle on the settings page'}
						onchange={(v) => save({ watermark_instagram: v })}
					/>
				</div>
			{/if}
			<SettingSwitch
				bind:checked={event.hidden_mark}
				label="Hidden ownership mark"
				hint="Invisible fingerprint in downloads and small exports; `pics verify file.jpg` names the event even after an as-is social re-upload. Dies to crops and edits."
				onchange={(v) => save({ hidden_mark: v })}
			/>
			<Callout tone="info">
				Guest downloads carry no camera metadata; the Artist name in settings becomes their EXIF © tag.
			</Callout>
			<Separator />
			{#if event.visibility === 'private'}<Callout tone="info">Private: links and slugs show nothing.</Callout>{/if}
			{#each [{ label: 'Link', url: event.share_url, note: 'guessable' }, { label: 'Random link', url: event.token_url, note: 'safe to post' }] as addr (addr.label)}
				<div class="flex gap-2">
					<Input
						readonly
						value={addr.url}
						aria-label={addr.label}
						title="{addr.label} ({addr.note})"
						class="font-mono text-xs"
						onfocus={(e) => e.currentTarget.select()}
					/>
					<Button variant="outline" onclick={() => copy(addr.url)}>
						{#if copied === addr.url}<Check />Copied{:else}<Copy />Copy{/if}
					</Button>
				</div>
			{/each}
			{#if qr}
				<button
					class="w-36 cursor-zoom-in rounded-lg bg-white p-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
					onclick={() => (showQr = true)}
					title="Show big, for people at the event"
				>
					<img src={qr} alt="QR code for the share link" class="block w-full [image-rendering:pixelated]" />
				</button>
			{/if}
			{#if event.visibility !== 'discoverable'}
				<div><Button variant="ghost" size="sm" onclick={() => (confirmRotate = true)}><RefreshCw />New link…</Button></div>
			{/if}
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
