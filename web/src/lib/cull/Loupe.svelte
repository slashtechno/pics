<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { Button } from '$lib/components/ui/button';
	import { appear } from '$lib/motion';
	import { largeUrl, originalUrl } from './api';
	import BurstCompare from './BurstCompare.svelte';
	import type { Cull } from './cull.svelte';
	import DecisionBar from './DecisionBar.svelte';
	import Filmstrip from './Filmstrip.svelte';
	import { hasJpeg } from './labels';
	import LoupeHeader from './LoupeHeader.svelte';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
	let zoomFailed = $state(false);

	$effect(() => {
		void p.id;
		zoomFailed = false;
	});

	// The page behind must not scroll under the viewer
	$effect(() => {
		document.body.style.overflow = 'hidden';
		return () => (document.body.style.overflow = '');
	});
</script>

<!-- Always dark, in both themes: photos are judged against a neutral dark surround -->
<div
	transition:appear|global
	class="dark fixed inset-0 z-40 grid grid-cols-1 grid-rows-[auto_1fr_auto_auto] bg-stage text-stage-foreground"
	role="dialog"
	aria-label="Photo viewer"
>
	<LoupeHeader {cull} />

	<div class="relative min-h-0">
		<div class="absolute inset-2 sm:inset-3">
		{#if cull.zoom && !zoomFailed && hasJpeg(p)}
			<div class="size-full overflow-auto">
				<img
					src={originalUrl(p.id, 'jpeg')}
					alt={p.stem}
					class="m-auto block max-w-none"
					onerror={() => ((zoomFailed = true), cull.say('info', 'No JPEG on the NAS yet; showing the preview'))}
				/>
			</div>
		{:else if cull.burst.length > 1 && !cull.zoom}
			<BurstCompare {cull} />
		{:else}
			<PhotoImage src={largeUrl(p.id)} alt={p.stem} fit="contain" lazy={false} />
		{/if}
		</div>
		{#each [-1, 1] as dir (dir)}
			<Button
				variant="ghost"
				size="icon-lg"
				aria-label={dir < 0 ? 'Previous photo' : 'Next photo'}
				class="absolute top-1/2 hidden -translate-y-1/2 rounded-full bg-black/40 text-white hover:bg-black/60 [@media(hover:none)]:inline-flex sm:inline-flex {dir < 0 ? 'left-2' : 'right-2'}"
				onclick={() => cull.move(dir)}
			>
				{#if dir < 0}<ChevronLeft />{:else}<ChevronRight />{/if}
			</Button>
		{/each}
	</div>

	<DecisionBar {cull} />
	<Filmstrip {cull} />
</div>
