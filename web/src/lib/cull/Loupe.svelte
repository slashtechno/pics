<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
		import { Button } from '$lib/components/ui/button';
	import { appear } from '$lib/motion';
	import { notify } from '$lib/toast';
	import { modal } from '$lib/viewer/modal';
	import { preload } from '$lib/viewer/preload';
	import { swipe } from '$lib/viewer/swipe';
	import ZoomPane from '$lib/viewer/ZoomPane.svelte';
	import { largeUrl, originalUrl } from './api';
	import BurstCompare from './BurstCompare.svelte';
	import type { Cull } from './cull.svelte';
	import DecisionBar from './DecisionBar.svelte';
	import Filmstrip from './Filmstrip.svelte';
	import { hasJpeg } from './labels';
	import { step } from './navigation';
	import LoupeHeader from './LoupeHeader.svelte';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
	let zoomFailed = $state(false);

	$effect(() => {
		void p.id;
		zoomFailed = false;
	});

	// Zoom needs the original JPEG; without one (RAW only, or it failed to load) there is nothing sharper than the preview to zoom into.
	$effect(() => {
		if (!cull.zoom || (hasJpeg(p) && !zoomFailed)) return;
		cull.zoom = false;
		notify('info', 'No JPEG on the NAS yet; showing the preview');
	});

	// The next and previous photos' previews, so arrowing through doesn't flash blank.
	$effect(() => {
		preload([-1, 1].map((d) => step(cull.frameOrder, cull.photos, cull.cursor, d)).map((id) => (id === null || id === cull.cursor ? null : largeUrl(id))));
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
	aria-modal="true"
	aria-label="Photo viewer"
	tabindex="-1"
	use:modal={{ restoreFocus: () => document.querySelector<HTMLElement>(`[data-photo-id="${cull.cursor}"] [data-cursor-surface]`) }}
>
	<LoupeHeader {cull} />

	<div class="relative min-h-0" use:swipe={{ onswipe: (d) => cull.move(d), disabled: cull.zoom }}>
		<div class="absolute inset-2 sm:inset-3">
		{#if cull.burst.length > 1 && !cull.zoom && !cull.singleFrame}
			<BurstCompare {cull} />
		{:else}
			<ZoomPane
				src={largeUrl(p.id)}
				full={cull.zoom && hasJpeg(p) && !zoomFailed ? originalUrl(p.id, 'jpeg') : null}
				alt={p.stem}
				bind:zoomed={cull.zoom}
				resetKey={cull.burst.length > 1 ? cull.burst[0].id : p.id}
				onfullerror={() => (zoomFailed = true)}
			/>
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
