<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import Share2 from '@lucide/svelte/icons/share-2';
	import Kbd from '$lib/components/Kbd.svelte';
	import { Button } from '$lib/components/ui/button';
	import { canExport } from '$lib/export/api';
	import { plural } from '$lib/format';
	import DecisionControls from './DecisionControls.svelte';
	import { KEY } from './keyboard';
	import type { Cull } from './cull.svelte';

	let { cull }: { cull: Cull } = $props();

	const count = $derived(cull.selection.size);
	const exportable = $derived(cull.selectedPhotos.filter((p) => canExport(p)).length);
</script>

<!-- One row of the bottom stack (see the event page): it says what the keys will act on, and does the
     same things they do. Sharing is staged like everywhere else, so the bar above states it first. -->
<div class="pointer-events-auto flex flex-wrap items-center justify-center gap-2 rounded-full border bg-background/95 px-4 py-2 shadow-lg backdrop-blur">
	<span class="text-sm font-medium">{plural(count, 'photo')} picked</span>
	<DecisionControls {cull} class="flex-wrap justify-center" />
	<Button
		variant="outline"
		size="sm"
		title="Staged: nothing is shared until you apply it"
		onclick={() => cull.stageShare()}
	>
		<Share2 />Share <Kbd class="max-sm:hidden">{KEY.stage}</Kbd>
	</Button>
	<Button variant="outline" size="sm" disabled={!exportable} onclick={() => (cull.exportScope = 'selected')}>
		<Download />Export
	</Button>
	<Button variant="ghost" size="sm" onclick={() => cull.stopPicking()}>Done</Button>
</div>

