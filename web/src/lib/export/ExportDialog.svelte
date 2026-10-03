<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import Camera from '@lucide/svelte/icons/camera';
	import Images from '@lucide/svelte/icons/images';
	import ChoiceCard from '$lib/components/ChoiceCard.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import { RadioGroup } from '$lib/components/ui/radio-group';
	import type { Cull } from '$lib/cull/cull.svelte';
	import type { EventOut } from '$lib/events/api';
	import { plural } from '$lib/format';
	import { canExport, zipUrl, type ExportTarget } from './api';

	let { event, cull }: { event: EventOut; cull: Cull } = $props();

	type Scope = 'current' | 'rated' | 'all';
	let open = $state(false);
	let target = $state<ExportTarget>('full');
	let scope = $state<Scope>('rated');
	let minRating = $state(3);

	const eligible = $derived(cull.photos.filter(canExport));
	const counts = $derived({
		current: cull.current && canExport(cull.current) ? 1 : 0,
		rated: eligible.filter((p) => p.rating >= minRating).length,
		all: eligible.length
	});
	const count = $derived(counts[scope]);
	const href = $derived(
		scope === 'current' && cull.current
			? zipUrl(event.id, target, { ids: [cull.current.id] })
			: zipUrl(event.id, target, { minRating: scope === 'rated' ? minRating : 0 })
	);
</script>

<Dialog.Root bind:open>
	<Dialog.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="outline"><Download />Export</Button>
		{/snippet}
	</Dialog.Trigger>
	<Dialog.Content class="max-h-dvh overflow-y-auto sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Export photos</Dialog.Title>
			<Dialog.Description>
				Download a zip to upload to Google Photos or Instagram. Rejected photos are never included.
			</Dialog.Description>
		</Dialog.Header>

		<div class="grid gap-2">
			<h3 class="text-sm font-medium">Send to</h3>
			<RadioGroup bind:value={target} class="grid gap-2">
				<ChoiceCard
					value="full"
					title="Google Photos"
					description="Full quality: the camera JPEG, untouched, with its capture date."
				/>
				<ChoiceCard
					value="instagram"
					title="Instagram"
					description="2048 px with metadata removed{event.watermark ? ' and your watermark' : ''}. Instagram recompresses photos and crops anything outside 4:5 to 1.91:1."
				/>
			</RadioGroup>
		</div>

		<div class="grid gap-2">
			<h3 class="text-sm font-medium">Which photos</h3>
			<RadioGroup bind:value={scope} class="grid gap-2">
				{#if cull.current}
					<ChoiceCard value="current" title="This photo ({cull.current.stem})" trailing={String(counts.current)} />
				{/if}
				<ChoiceCard value="rated" title="Rated {minRating}+ stars" trailing={String(counts.rated)}>
					<StarRating size="lg" value={minRating} onchange={(v) => ((minRating = Math.max(1, v)), (scope = 'rated'))} />
				</ChoiceCard>
				<ChoiceCard value="all" title="Everything not rejected" trailing={String(counts.all)} />
			</RadioGroup>
		</div>

		<Dialog.Footer>
			<Button {href} download disabled={count === 0} onclick={() => (open = false)}>
				<Download />Download zip{count ? ` (${plural(count, 'photo')})` : ''}
			</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
