<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
		import { Button } from '$lib/components/ui/button';
	import { detailOf } from '$lib/api/client';
	import { appear } from '$lib/motion';
	import { notify } from '$lib/toast';
	import { modal } from '$lib/viewer/modal';
	import { preload } from '$lib/viewer/preload';
	import { swipe } from '$lib/viewer/swipe';
	import ZoomPane from '$lib/viewer/ZoomPane.svelte';
	import { fullUrl, largeUrl } from './api';
	import BurstCompare from './BurstCompare.svelte';
	import type { Cull } from './cull.svelte';
	import DecisionBar from './DecisionBar.svelte';
	import { isInTrash } from './labels';
	import Filmstrip from './Filmstrip.svelte';
	import { step } from './navigation';
	import LoupeHeader from './LoupeHeader.svelte';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);

	/** The <img> only says "failed"; asking again gets the server's reason (it answers errors as JSON). */
	async function fullFailed(id: number, rev: string | undefined) {
		const r = await fetch(fullUrl(id, rev)).catch(() => null);
		if (r?.ok) return void r.body?.cancel(); // it loaded this time
		const reason = r ? detailOf(await r.json().catch(() => null)) : "Can't reach the hub";
		notify('error', "Couldn't load the full size; showing the fitted picture", reason);
	}
	// The next and previous photos' previews, so arrowing through doesn't flash blank.
	$effect(() => {
		preload([-1, 1].map((d) => step(cull.frameOrder, cull.photos, cull.cursor, d)).map((id) => {
			const next = id === null || id === cull.cursor ? undefined : cull.photos.find((q) => q.id === id);
			return next ? largeUrl(next.id, next.preview_rev) : null;
		}));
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
				src={largeUrl(p.id, p.preview_rev)}
				full={cull.zoom ? fullUrl(p.id, p.preview_rev) : null}
				alt={p.stem}
				bind:zoomed={cull.zoom}
				resetKey={cull.burst.length > 1 ? cull.burst[0].id : p.id}
				onfullerror={() => fullFailed(p.id, p.preview_rev)}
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

	{#if !isInTrash(cull.current!)}<DecisionBar {cull} />{/if}
	<Filmstrip {cull} />
</div>
