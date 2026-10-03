<script lang="ts">
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import ExportDialog from '$lib/export/ExportDialog.svelte';
	import type { EventOut } from '$lib/events/api';
	import SharePanel from '$lib/events/SharePanel.svelte';
	import { day, plural } from '$lib/format';
	import ApplyPanel from './ApplyPanel.svelte';
	import type { Cull } from './cull.svelte';
	import { isVisibleToStrangers } from './labels';

	let { event = $bindable(), cull }: { event: EventOut; cull: Cull } = $props();
</script>

<PageHeader title={event.name}>
	{#snippet description()}
		{day(event.date)} · {plural(cull.photos.length, 'photo')} · {cull.counts.undecided} undecided
		{#if cull.pendingFiles}
			<span class="ml-2 inline-flex items-center gap-1.5">
				<LoaderCircle class="size-3.5 animate-spin" />Uploading {plural(cull.pendingFiles, 'file')}…
			</span>
		{/if}
	{/snippet}
	{#snippet actions()}
		<ExportDialog {event} {cull} />
		<SharePanel bind:event sharedCount={cull.photos.filter(isVisibleToStrangers).length} total={cull.photos.length} />
		<ApplyPanel {cull} />
	{/snippet}
</PageHeader>
