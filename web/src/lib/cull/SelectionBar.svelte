<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import Share2 from '@lucide/svelte/icons/share-2';
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/format';
	import ExportDialog from '$lib/export/ExportDialog.svelte';
	import { canExport } from '$lib/export/api';
	import type { Cull } from './cull.svelte';
	import type { Decision } from './api';
	import { DECISIONS } from './labels';
	import type { EventOut } from '$lib/events/api';

	let { cull, event }: { cull: Cull; event: EventOut } = $props();

	let exportOpen = $state(false);
	const count = $derived(cull.selection.size);
	const exportable = $derived(cull.selectedPhotos.filter(canExport).length);

	function decide(d: Decision) {
		cull.decide(d);
	}
</script>

<!-- One row of the bottom stack (see the event page): it says what the keys will act on, and does the
     same things they do. Sharing is staged like everywhere else, so the bar above states it first. -->
<div class="pointer-events-auto flex flex-wrap items-center justify-center gap-2 rounded-full border bg-background/95 px-4 py-2 shadow-lg backdrop-blur">
	<span class="text-sm font-medium">{plural(count, 'photo')} picked</span>
	{#each Object.entries(DECISIONS) as [d, meta] (d)}
		<Button variant="outline" size="sm" onclick={() => decide(d as Decision)}>{meta.short}</Button>
	{/each}
	<Button
		variant="outline"
		size="sm"
		title="Staged: nothing is shared until you apply it"
		onclick={() => cull.stageShare()}
	>
		<Share2 />Share
	</Button>
	<Button variant="outline" size="sm" disabled={!exportable} onclick={() => (exportOpen = true)}>
		<Download />Export
	</Button>
	<Button variant="ghost" size="sm" onclick={() => cull.stopPicking()}>Done</Button>
</div>

<ExportDialog {event} {cull} bind:open={exportOpen} defaultScope="selected" trigger={false} />
