<script lang="ts">
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/format';
	import type { Cull } from './cull.svelte';
	import { KEY } from './keyboard';

	let { cull }: { cull: Cull } = $props();
	const pending = $derived(cull.stagedShared.size);
	const toShare = $derived([...cull.stagedShared.values()].filter(Boolean).length);
</script>

<!-- Sharing is staged, so this row of the bottom stack (see the event page) is the only way to save it.
     It is above the loupe, so a staged share stays visible while you look at one photo. -->
{#if pending}
	<div class="pointer-events-auto flex items-center gap-2 rounded-full border bg-popover px-4 py-2 text-sm shadow-lg">
		<span class="whitespace-nowrap">
			{plural(pending, 'photo')} staged:
			{#if toShare}<b class="text-shared">{toShare} to share</b>{/if}
			{#if pending > toShare}{#if toShare}· {/if}{pending - toShare} to unshare{/if}
		</span>
		<Button size="sm" onclick={() => cull.applySharing()}>Save sharing<kbd class="ml-1 text-[10px]">{KEY.saveSharing}</kbd></Button>
		<Button size="sm" variant="ghost" onclick={() => cull.discardShare()}>Discard</Button>
	</div>
{/if}
