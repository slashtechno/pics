<script lang="ts">
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/format';
	import type { Cull } from './cull.svelte';

	let { cull }: { cull: Cull } = $props();
	const pending = $derived(cull.stagedShared.size);
	const toShare = $derived([...cull.stagedShared.values()].filter(Boolean).length);
</script>

<!-- Sharing is staged; this bar (fixed, above the loupe) is the only way to save it. -->
{#if pending}
	<div class="fixed inset-x-0 bottom-4 z-50 flex justify-center px-4">
		<div class="flex items-center gap-2 rounded-full border bg-popover px-4 py-2 text-sm shadow-lg">
			<span class="whitespace-nowrap">
				{plural(pending, 'photo')} staged:
				{#if toShare}<b class="text-shared">{toShare} to share</b>{/if}
				{#if pending > toShare}{#if toShare}· {/if}{pending - toShare} to unshare{/if}
			</span>
			<Button size="sm" onclick={() => cull.applySharing()}>Apply<kbd class="ml-1 text-[10px]">A</kbd></Button>
			<Button size="sm" variant="ghost" onclick={() => cull.discardShare()}>Discard</Button>
		</div>
	</div>
{/if}