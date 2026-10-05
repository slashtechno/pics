<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import { untrack } from 'svelte';
	import ChoiceCard from '$lib/components/ChoiceCard.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { RadioGroup } from '$lib/components/ui/radio-group';
	import type { Cull } from '$lib/cull/cull.svelte';
	import type { EventOut } from '$lib/events/api';
	import { plural } from '$lib/format';
	import { guard } from '$lib/guard.svelte';
	import { canExport, zipUrl, type ExportTarget } from './api';

	type Scope = 'current' | 'selected' | 'rated' | 'all';

	let {
		event,
		cull,
		open = $bindable(false),
		defaultScope,
		trigger = true // off where the caller has its own button: two Export buttons is one too many
	}: {
		event: EventOut;
		cull: Cull;
		open?: boolean;
		defaultScope?: Scope;
		trigger?: boolean;
	} = $props();
	const download = guard();

	let target = $state<ExportTarget>('full');
	let scope = $state<Scope>('rated');
	let minRating = $state(3);
	const eligible = $derived(cull.photos.filter(canExport));
	const pickedIds = $derived(cull.selectedPhotos.filter(canExport).map((p) => p.id));
	const counts = $derived({
		current: cull.current && canExport(cull.current) ? 1 : 0,
		selected: pickedIds.length,
		rated: eligible.filter((p) => p.rating >= minRating).length,
		all: eligible.length
	});
	const count = $derived(counts[scope]);

	// Picks the scope once per opening: the photos reload every 5 s during an import, and that must not reset it.
	$effect(() => {
		if (open) scope = untrack(() => defaultScope ?? (pickedIds.length ? 'selected' : 'rated'));
	});
	const href = $derived(
		scope === 'current' && cull.current
			? zipUrl(event.id, target, { ids: [cull.current.id] })
			: scope === 'selected'
				? zipUrl(event.id, target, { ids: pickedIds })
				: zipUrl(event.id, target, { minRating: scope === 'rated' ? minRating : 0 })
	);
</script>

<Dialog.Root bind:open>
	{#if trigger}
		<Dialog.Trigger>
			{#snippet child({ props })}
				<Button {...props} variant="outline"><Download />Export</Button>
			{/snippet}
		</Dialog.Trigger>
	{/if}
	<Dialog.Content class="max-h-dvh overflow-y-auto sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Export photos</Dialog.Title>
			<Dialog.Description>
				Download a zip. Full quality is the untouched camera file; Small is the sharing size. Rejected photos
				are never included.
			</Dialog.Description>
		</Dialog.Header>

		<div class="grid gap-2">
			<h3 class="text-sm font-medium">Send to</h3>
			<RadioGroup bind:value={target} class="grid gap-2">
				<ChoiceCard
					value="full"
					title="Full quality — untouched"
					description="The camera file byte-for-byte, plus the RAWs. Tags, capture date, everything."
				/>
				<ChoiceCard
					value="small"
					title="Small — 2400 px, modified"
					description="Camera metadata stripped; your © tag if Artist is set{event.watermark ? '; watermark stamped' : ''}{event.hidden_mark ? '; hidden mark' : ''}."
				/>
			</RadioGroup>
		</div>

		<div class="grid gap-2">
			<h3 class="text-sm font-medium">Which photos</h3>
			<RadioGroup bind:value={scope} class="grid gap-2">
				{#if cull.current}
					<ChoiceCard value="current" title="This photo ({cull.current.stem})" trailing={String(counts.current)} />
				{/if}
				{#if counts.selected}
					<ChoiceCard value="selected" title="The picked photos" trailing={String(counts.selected)} />
				{/if}
				<ChoiceCard value="rated" title="Rated {minRating}+ stars" trailing={String(counts.rated)}>
					<StarRating size="lg" label="Minimum stars" value={minRating} onchange={(v) => ((minRating = Math.max(1, v)), (scope = 'rated'))} />
				</ChoiceCard>
				<ChoiceCard value="all" title="Everything not rejected" trailing={String(counts.all)} />
			</RadioGroup>
			<p class="text-xs text-muted-foreground">
				Decisions apply immediately: rejected never exports, "JPEG only" / "RAW only" pick the surviving file (a RAW-only
				photo exports the JPEG inside the RAW), still-uploading photos are skipped.
			</p>
		</div>

		<Dialog.Footer>
			<p class="text-xs text-muted-foreground" aria-live="polite">
				{target === 'full'
					? 'Untouched camera file: your tags and capture date stay in; no watermark, no mark.'
					: `Camera metadata stripped; © tag if Artist is set${event.watermark ? '; this event watermarks' : ''}${event.hidden_mark ? '; this event marks' : ''}.`}
			</p>
			<Button
				{href}
				download
				disabled={count === 0 || download.busy}
				aria-busy={download.busy}
				onclick={(e) => (!download.press() ? e.preventDefault() : (open = false))}
			>
				<Download />Download zip{count ? ` (${plural(count, 'photo')})` : ''}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
