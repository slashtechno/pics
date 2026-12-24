<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import { untrack } from 'svelte';
	import ChoiceCard from '$lib/components/ChoiceCard.svelte';
	import SettingSwitch from '$lib/components/SettingSwitch.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { RadioGroup } from '$lib/components/ui/radio-group';
	import type { PhotoOut } from '$lib/api/hub/types.gen';
	import type { Cull } from '$lib/cull/cull.svelte';
	import { canShareFiles } from '$lib/download';
	import type { EventOut } from '$lib/events/api';
	import { plural } from '$lib/format';
	import { guard } from '$lib/guard.svelte';
	import { stars, UNRATED_STARS } from '$lib/stars';
	import { canExport, exportUrl, fetchExport, onNas, type ExportOptions, type ExportScope } from './api';
	import ShareFile from './ShareFile.svelte';

	// Opened by setting `cull.exportScope` (the header, the picked-photos bar and the loupe all do).
	let { event, cull }: { event: EventOut; cull: Cull } = $props();
	// Not `disabled` while busy: that drops the link's href before the browser has acted on the click.
	const download = guard();

	let scope = $state<ExportScope>('current');
	let minRating = $state(3);
	let raw = $state(false);
	let jpeg = $state(true);
	let reduce = $state(true);
	let watermark = $state(false);
	let hiddenMark = $state(false);
	const options = $derived<ExportOptions>({ raw, jpeg, reduce: jpeg && reduce, watermark: jpeg && watermark, hidden_mark: jpeg && hiddenMark });
	const redrawn = $derived(options.reduce || options.watermark || options.hidden_mark);

	// The JPEG settings start from the event's, once per opening: the photos reload every 5 s during an
	// import, and that must not reset what was just chosen.
	$effect(() => {
		const opened = cull.exportScope;
		if (opened === null) return;
		untrack(() => {
			scope = opened;
			raw = false;
			jpeg = true;
			reduce = event.reduce_downloads;
			watermark = event.watermark;
			hiddenMark = event.hidden_mark;
		});
	});

	const candidates = $derived<Record<ExportScope, PhotoOut[]>>({
		current: cull.current ? [cull.current] : [],
		selected: cull.selectedPhotos,
		rated: cull.photos.filter((p) => stars(p) >= minRating),
		all: cull.photos
	});
	const countOf = (s: ExportScope) => candidates[s].filter((p) => canExport(p, options)).length;
	const chosen = $derived(candidates[scope].filter((p) => canExport(p, options)));
	// A JPEG each, and a RAW each when asked for: one file comes as itself, more come as a zip.
	const files = $derived(chosen.reduce((n, p) => n + (jpeg ? 1 : 0) + (raw && onNas(p, 'raw') ? 1 : 0), 0));
	// The server decides which file a photo is seen through; the stamp on its previews says what that was.
	const fromRaw = $derived(jpeg ? chosen.filter((p) => p.preview_source === 'raw_embedded').length : 0);
	const href = $derived(
		exportUrl(
			event.id,
			options,
			scope === 'rated' || scope === 'all'
				? { minRating: scope === 'rated' ? minRating : 0 }
				: { ids: chosen.map((p) => p.id) }
		)
	);
	const close = () => (cull.exportScope = null);
	// Where the browser can hand a file to another app (phones, and desktop over https), one JPEG can also be sent there.
	const shareable = $derived(canShareFiles && scope === 'current' && options.jpeg && !raw && files === 1);
</script>

<Dialog.Root open={cull.exportScope !== null} onOpenChange={(open) => !open && close()}>
	<Dialog.Content class="max-h-dvh overflow-y-auto sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Export</Dialog.Title>
			<Dialog.Description>
				One file downloads as itself, several as a zip. Rejected photos and files still uploading are left out.
			</Dialog.Description>
		</Dialog.Header>

		<div class="grid gap-3">
			<h3 class="text-sm font-medium">Files</h3>
			<SettingSwitch bind:checked={raw} label="RAW" hint="The stored file, never modified." />
			<SettingSwitch bind:checked={jpeg} label="JPEG" hint="The camera's JPEG. A photo kept as RAW only gives the JPEG inside its RAW." />
		</div>

		{#if jpeg}
			<div class="grid gap-3">
				<h3 class="text-sm font-medium">JPEG <span class="font-normal text-muted-foreground">· starts from this event's settings</span></h3>
				<SettingSwitch bind:checked={reduce} label="Reduce to 2400 px" hint="Smaller files, JPEG quality 85. Off keeps the full size at quality 95." />
				<SettingSwitch bind:checked={watermark} label="Visible watermark" hint="Your profile links, bottom right." />
				<SettingSwitch bind:checked={hiddenMark} label="Hidden ownership mark" hint="Your Artist name, invisible in the picture; `pics verify` reads it back from a copy." />
				<p class="text-xs text-muted-foreground" aria-live="polite">
					{redrawn
						? 'Drawn again: camera metadata (GPS, serial number) is removed, and your © tag added if Artist is set.'
						: 'The camera file as stored: its tags and capture date stay in.'}
				</p>
				{#if fromRaw}
					<p class="text-xs text-muted-foreground">
						{plural(fromRaw, 'photo')} {fromRaw === 1 ? 'has' : 'have'} no JPEG of {fromRaw === 1 ? 'its' : 'their'} own, so
						the one inside the RAW is used: full resolution, but compressed harder than a camera JPEG.
						{redrawn ? '' : 'Its orientation, capture time and camera are copied onto it.'}
					</p>
				{/if}
			</div>
		{/if}

		<div class="grid gap-2">
			<h3 class="text-sm font-medium">Which photos</h3>
			<RadioGroup bind:value={scope} class="grid gap-2">
				{#if cull.current}
					<ChoiceCard value="current" title="This photo ({cull.current.stem})" trailing={String(countOf('current'))} />
				{/if}
				{#if cull.selection.size}
					<ChoiceCard value="selected" title="The picked photos" trailing={String(countOf('selected'))} />
				{/if}
				<ChoiceCard
					value="rated"
					title="Rated {minRating}+ stars"
					description={minRating <= UNRATED_STARS ? `Photos you haven't rated count as ${UNRATED_STARS}.` : undefined}
					trailing={String(countOf('rated'))}
				>
					<StarRating size="lg" label="Minimum stars" value={minRating} onchange={(v) => ((minRating = Math.max(1, v)), (scope = 'rated'))} />
				</ChoiceCard>
				<ChoiceCard value="all" title="Everything not rejected" trailing={String(countOf('all'))} />
			</RadioGroup>
		</div>

		<Dialog.Footer>
			{#if shareable}
				<ShareFile
					load={() => fetchExport(event.id, chosen[0].id, options)}
					name="{chosen[0].stem}.jpg"
					key={href}
					ondone={close}
				/>
			{/if}
			<Button
				{href}
				download=""
				disabled={files === 0}
				aria-busy={download.busy}
				onclick={(e) => (!download.press() ? e.preventDefault() : setTimeout(close))}
			>
				<Download />{files === 1 ? 'Download' : 'Download zip'}{files ? ` (${plural(files, 'file')})` : ''}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
