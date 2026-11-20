<script lang="ts">
	import Columns2 from '@lucide/svelte/icons/columns-2';
	import Images from '@lucide/svelte/icons/images';
	import Download from '@lucide/svelte/icons/download';
	import Globe from '@lucide/svelte/icons/globe';
	import X from '@lucide/svelte/icons/x';
	import ZoomIn from '@lucide/svelte/icons/zoom-in';
	import ZoomOut from '@lucide/svelte/icons/zoom-out';
	import Kbd from '$lib/components/Kbd.svelte';
	import Pill from '$lib/components/Pill.svelte';
	import { Button } from '$lib/components/ui/button';
	import { time } from '$lib/format';
	import { cn } from '$lib/utils';
	import type { Cull } from './cull.svelte';
	import { filesLabel, hasTrashedFile } from './labels';
	import PhotoBadges from './PhotoBadges.svelte';
	import PictureSource from './PictureSource.svelte';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
</script>

<header class="flex items-center justify-between gap-3 loupe-bar border-b px-3 py-2 sm:px-4">
	<div class="grid min-w-0 flex-1 gap-1">
		<div class="flex min-w-0 items-baseline gap-2">
			<strong class="truncate font-mono text-sm">{p.stem}</strong>
			{#if filesLabel(p)}<Pill>{filesLabel(p)}</Pill>{/if}
			<PictureSource photo={p} />
			<span class="truncate text-xs text-muted-foreground">{time(p.captured_at)}<span class="max-sm:hidden">{' · '}{p.camera}</span></span>
		</div>
		<div class="max-sm:hidden"><PhotoBadges photo={p} stagedShared={cull.stagedShared} cover={cull.coverPhotoId === p.id} /></div>
		{#if hasTrashedFile(p)}
			<span class="flex items-center gap-2 text-xs text-muted-foreground">
				<span class="max-sm:hidden">{filesLabel(p) ? 'A file is in the trash.' : 'In the trash.'}</span>
				<Button variant="outline" size="sm" onclick={() => cull.decide('keep_both')}>Restore</Button>
				<span class="max-sm:hidden">Brings every file back once you apply in Free up space{p.decision === 'reject' ? ', unshared' : ''}.</span>
			</span>
		{/if}
	</div>
	<div class="flex shrink-0 items-center gap-1">
		<Button
			variant="ghost"
			size="sm"
			aria-pressed={cull.stagedShared.get(p.id) ?? p.shared}
			aria-label="Shared with guests (S) — staged, apply to save"
			title="Shared with guests (S) — staged; press A to save"
			class={cn('relative', cull.stagedShared.get(p.id) ?? p.shared ? 'text-shared' : '')}
			onclick={() => cull.stageShare()}
		>
			<Globe />
			<span class="max-lg:sr-only">
				{#if cull.stagedShared.has(p.id)}{cull.stagedShared.get(p.id) ? 'Shared · staged' : 'Unshare · staged'}{:else if p.shared}Shared{:else}Share with guests{/if}
			</span>
			{#if cull.stagedShared.has(p.id)}<span class="absolute -top-0.5 right-0 size-2 rounded-full bg-shared ring-2 ring-stage"></span>{/if}
		</Button>
		<Button
			variant="ghost"
			size="sm"
			aria-pressed={cull.coverIsPicked && cull.coverPhotoId === p.id}
			aria-label="Use as the event's cover (C)"
			title="Use as the event's cover (C); on the cover already: back to the event's own choice"
			class={cn(cull.coverIsPicked && cull.coverPhotoId === p.id && 'text-primary')}
			onclick={() => cull.toggleCover()}
		>
			<Images /><span class="max-lg:sr-only">Cover</span>
		</Button>
		<Button variant="ghost" size="sm" aria-label="Export this photo" onclick={() => (cull.exportScope = 'current')}>
			<Download /><span class="max-lg:sr-only">Export</span>
		</Button>
		{#if cull.burst.length > 1}
			<Button
				variant="ghost"
				size="sm"
				aria-pressed={cull.singleFrame}
				aria-label={cull.singleFrame ? 'Show the burst side by side' : 'Fit one frame to the screen'}
				onclick={() => cull.toggleSingleFrame()}
			>
				<Columns2 /><span class="max-lg:sr-only">{cull.singleFrame ? 'Burst' : 'One frame'}</span>
				<Kbd class="max-md:hidden">F</Kbd>
			</Button>
		{/if}
		<Button variant="ghost" size="sm" aria-label={cull.zoom ? 'Fit to screen' : 'Zoom to 100%'} onclick={() => (cull.zoom = !cull.zoom)}>
			{#if cull.zoom}<ZoomOut />{:else}<ZoomIn />{/if}<span class="max-lg:sr-only">{cull.zoom ? 'Fit' : 'Zoom'}</span>
			<Kbd class="max-md:hidden">Z</Kbd>
		</Button>
		<Button variant="ghost" size="sm" aria-label="Close" onclick={() => cull.closeLoupe()}>
			<X /><Kbd class="max-md:hidden">Esc</Kbd>
		</Button>
	</div>
</header>
