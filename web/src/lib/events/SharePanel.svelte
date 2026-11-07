<script lang="ts">
	import Share2 from '@lucide/svelte/icons/share-2';
	import Callout from '$lib/components/Callout.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import SegmentedControl from '$lib/components/SegmentedControl.svelte';
	import SettingSwitch from '$lib/components/SettingSwitch.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Label } from '$lib/components/ui/label';
	import { Separator } from '$lib/components/ui/separator';
	import { Textarea } from '$lib/components/ui/textarea';
	import * as Sheet from '$lib/components/ui/sheet';
	import { errorMessage } from '$lib/api/client';
	import { notify } from '$lib/toast';
	import { SORTS } from '$lib/sort';
	import { newAddress, updateEvent, type EventOut, type EventPatch } from './api';
	import AddressSection from './AddressSection.svelte';
	import ShareLink from './ShareLink.svelte';
	import { profile, type ProfileOut } from '$lib/share/api';

	let { event = $bindable(), sharedCount, total }: { event: EventOut; sharedCount: number; total: number } = $props();

	let confirmRotate = $state(false);

	let who = $state<ProfileOut | null>(null);
	let notice = $state('');

	$effect(() => {
		notice = event.notice;
	});

	// Only the watermark hints use this; without it they fall back to "set it on the settings page".
	$effect(() => {
		profile().then((a) => (who = a), () => {});
	});

	// The generated EventOut types `visibility` as a plain string.
	type Visibility = NonNullable<EventPatch['visibility']>;
	const VISIBILITIES = [
		{ value: 'private', label: 'Private', hint: 'nothing is public' },
		{ value: 'link', label: 'Link only', hint: 'with the link' },
		{ value: 'discoverable', label: 'Discoverable', hint: 'also on the home page' }
	] as const;

	/** Saves one setting. Returns false on failure so the switch flips back. */
	async function save(patch: Partial<EventPatch>) {
		try {
			event = await updateEvent(event.id, patch);
			return true;
		} catch (e) {
			notify('error', errorMessage(e));
			return false;
		}
	}

	async function freshAddress() {
		confirmRotate = false;
		try {
			event = await newAddress(event.id);
			notify('success', 'New random link. The old one still works, as an alias you can remove.');
		} catch (e) {
			notify('error', errorMessage(e));
		}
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
			<SegmentedControl
				label="Who can see this event"
				options={VISIBILITIES}
				value={event.visibility as Visibility}
				onchange={(v) => save({ visibility: v })}
			/>
			{#if event.visibility !== 'private'}
				<AddressSection {event} {save} onrandom={() => (confirmRotate = true)} />
			{/if}
			<div class="grid gap-1.5">
				<Label for="notice" class="font-medium">Notice</Label>
				<Textarea
					id="notice"
					bind:value={notice}
					rows={3}
					placeholder="**Free to use** — credit @you · [the full set](https://…)"
					onchange={() => save({ notice })}
				/>
				<p class="text-xs text-muted-foreground">
					Shown under the gallery's title. **bold**, *italic*, [links](https://…) — lines stay
					lines. Saved when you click away.
				</p>
			</div>
			<SettingSwitch
				bind:checked={event.gallery}
				label="Gallery"
				hint="Guests can browse all shared photos, e.g. if their face isn't in them."
				onchange={(v) => save({ gallery: v })}
			/>
			{#if event.gallery}
				<SegmentedControl
					label="Order guests see photos in"
					options={SORTS}
					value={event.sort}
					onchange={(v) => save({ sort: v })}
					class="-mt-2 ml-6"
				/>
			{/if}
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
				hint="Your Artist name, invisible in downloads and in exports that ask for it; `pics verify file.jpg` says it's yours even after an as-is social re-upload. Dies to crops and edits."
				onchange={(v) => save({ hidden_mark: v })}
			/>
			<Callout tone="info">
				Guest downloads carry no camera metadata; the Artist name in settings becomes their EXIF © tag.
			</Callout>
			<Separator />
			<ShareLink {event} onrotate={() => (confirmRotate = true)} />
		</div>
	</Sheet.Content>
</Sheet.Root>

<ConfirmDialog bind:open={confirmRotate} title="Replace the link with a random one?" confirmLabel="New random link" onconfirm={freshAddress}>
	<p>
		The event gets a fresh, unguessable address. Your current one keeps working as an alias below — remove it
		there when you want the old link to stop working.
	</p>
</ConfirmDialog>
