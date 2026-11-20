<script lang="ts">
	import ChartColumn from '@lucide/svelte/icons/chart-column';
	import Download from '@lucide/svelte/icons/download';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import { Button } from '$lib/components/ui/button';
	import type { EventOut } from '$lib/events/api';
	import SharePanel from '$lib/events/SharePanel.svelte';
	import { day, plural } from '$lib/format';
	import ApplyPanel from './ApplyPanel.svelte';
	import type { Cull } from './cull.svelte';
	import { isVisibleToGuests } from './labels';

	let { event = $bindable(), cull }: { event: EventOut; cull: Cull } = $props();
</script>

<PageHeader title={event.name}>
	{#snippet description()}
		{day(event.date)} · {plural(cull.live.length, 'photo')} · {cull.counts.undecided} undecided{#if cull.photos.length > cull.live.length}{' · '}{cull.photos.length - cull.live.length} in trash{/if}
		{#if cull.pendingFiles}
			<span class="ml-2 inline-flex items-center gap-1.5">
				<LoaderCircle class="size-3.5 animate-spin" />Uploading {plural(cull.pendingFiles, 'file')}…
			</span>
		{/if}
	{/snippet}
	{#snippet actions()}
		<Button variant="ghost" href="/events/{event.id}/activity"><ChartColumn />Activity</Button>
		<!-- The smallest thing you could mean: the picked photos, else the one under the cursor -->
		<Button
			variant="outline"
			onclick={() => (cull.exportScope = cull.selection.size ? 'selected' : cull.current ? 'current' : 'rated')}
		>
			<Download />Export
		</Button>
		<SharePanel bind:event sharedCount={cull.live.filter(isVisibleToGuests).length} total={cull.live.length} />
		<ApplyPanel {cull} />
	{/snippet}
</PageHeader>
