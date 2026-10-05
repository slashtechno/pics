<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import { guard } from '$lib/guard.svelte';
	import Globe from '@lucide/svelte/icons/globe';
	import X from '@lucide/svelte/icons/x';
	import ZoomIn from '@lucide/svelte/icons/zoom-in';
	import ZoomOut from '@lucide/svelte/icons/zoom-out';
	import Kbd from '$lib/components/Kbd.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import ShareButton from '$lib/export/ShareButton.svelte';
	import { time } from '$lib/format';
	import { originalUrl } from './api';
	import type { Cull } from './cull.svelte';
	import { isInTrash } from './labels';
	import PhotoBadges from './PhotoBadges.svelte';
import { cn } from '$lib/utils';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
	const downloads = $derived(p.files.filter((f) => f.state === 'present' || f.state === 'trashed'));
	const download = guard(); // a full-size original is the biggest thing this screen can ask for
</script>

<header class="flex items-center justify-between gap-3 border-b border-white/10 bg-black/40 px-3 py-2 sm:px-4">
	<div class="grid min-w-0 flex-1 gap-1">
		<div class="flex min-w-0 items-baseline gap-2">
			<strong class="truncate font-mono text-sm">{p.stem}</strong>
			<span class="truncate text-xs text-muted-foreground">{time(p.captured_at)}<span class="max-sm:hidden">{' · '}{p.camera}</span></span>
		</div>
		<div class="max-sm:hidden"><PhotoBadges photo={p} stagedShared={cull.stagedShared} cover={cull.coverPhotoId === p.id} /></div>
		{#if isInTrash(p)}
			<span class="text-xs text-muted-foreground max-sm:hidden">In trash: restore by changing its decision and applying</span>
		{/if}
	</div>
	<div class="flex shrink-0 items-center gap-1">
		<Button
			variant="ghost"
			size="sm"
			aria-pressed={cull.stagedShared.get(p.id) ?? p.shared}
			aria-label="Shared with guests (S) — staged, apply to save"
			title="Shared with guests (S) — staged; press A or Apply to save"
			class={cn('relative', cull.stagedShared.get(p.id) ?? p.shared ? 'text-shared' : '')}
			onclick={() => cull.stageShare()}
		>
			<Globe />
			<span class="max-lg:sr-only">
				{#if cull.stagedShared.has(p.id)}{cull.stagedShared.get(p.id) ? 'Shared · staged' : 'Unshare · staged'}{:else if p.shared}Shared{:else}Share with guests{/if}
			</span>
			{#if cull.stagedShared.has(p.id)}<span class="absolute -top-0.5 right-0 size-2 rounded-full bg-shared ring-2 ring-stage"></span>{/if}
		</Button>
		<ShareButton id={p.id} stem={p.stem} />
		{#if downloads.length}
			<DropdownMenu.Root>
				<DropdownMenu.Trigger>
					{#snippet child({ props })}
						<Button {...props} variant="ghost" size="sm" aria-label="Download original"><Download /><span class="max-lg:sr-only">Original</span></Button>
					{/snippet}
				</DropdownMenu.Trigger>
				<DropdownMenu.Content align="end">
					{#each downloads as f (f.id)}
						<DropdownMenu.Item>
							{#snippet child({ props })}
								<a
									{...props}
									href={originalUrl(p.id, f.kind as 'jpeg' | 'raw')}
									download
									onclick={(e) => !download.press() && e.preventDefault()}
									>{f.kind === 'raw' ? 'RAW' : 'JPEG'} original</a
								>
							{/snippet}
						</DropdownMenu.Item>
					{/each}
				</DropdownMenu.Content>
			</DropdownMenu.Root>
		{/if}
		<Button variant="ghost" size="sm" aria-label={cull.zoom ? 'Fit to screen' : 'Zoom to 100%'} onclick={() => (cull.zoom = !cull.zoom)}>
			{#if cull.zoom}<ZoomOut />{:else}<ZoomIn />{/if}<span class="max-lg:sr-only">{cull.zoom ? 'Fit' : 'Zoom'}</span>
			<Kbd class="max-md:hidden">Z</Kbd>
		</Button>
		<Button variant="ghost" size="sm" aria-label="Close" onclick={() => ((cull.loupe = false), (cull.zoom = false))}>
			<X /><Kbd class="max-md:hidden">Esc</Kbd>
		</Button>
	</div>
</header>
