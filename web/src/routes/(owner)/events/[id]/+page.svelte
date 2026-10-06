<script lang="ts">
	import { page } from '$app/state';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingGrid from '$lib/components/LoadingGrid.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { Cull } from '$lib/cull/cull.svelte';
	import CullHeader from '$lib/cull/CullHeader.svelte';
	import { handleKey } from '$lib/cull/keyboard';
	import Loupe from '$lib/cull/Loupe.svelte';
	import CullGrid from '$lib/cull/CullGrid.svelte';
	import SelectionBar from '$lib/cull/SelectionBar.svelte';
	import ShortcutsDialog from '$lib/cull/ShortcutsDialog.svelte';
	import StagedShareBar from '$lib/cull/StagedShareBar.svelte';
	import Toolbar from '$lib/cull/Toolbar.svelte';
	import { getEvent, updateEvent, type EventOut } from '$lib/events/api';
	import ExportDialog from '$lib/export/ExportDialog.svelte';
	import { notify } from '$lib/toast';

	const id = Number(page.params.id);
	const cull = new Cull(id);
	let event = $state<EventOut | null>(null);
	let error = $state('');
	let help = $state(false);

	async function readEvent() {
		try {
			const e = await getEvent(id);
			event = e;
			cull.coverFrom(e.cover, e.cover_photo_id !== null);
			cull.defaultSort = e.sort;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	/** The `c` key: pick the cover, or hand the choice back to the event (cover_photo_id 0 = automatic).
	 *  Failures are a toast, not `error`: a rejected cover must not take the whole cull screen down. */
	async function setCover(photoId: number | null) {
		try {
			const updated = await updateEvent(id, { cover_photo_id: photoId ?? 0 });
			event = updated;
			cull.coverFrom(updated.cover, updated.cover_photo_id !== null);
			notify('success', photoId === null ? 'Cover back to the event’s own choice' : 'Cover set');
		} catch (e) {
			notify('error', 'Could not set the cover', errorMessage(e));
		}
	}
	cull.onCover = setCover;
	cull.onEventEdited = readEvent;

	$effect(() => {
		readEvent();
		cull.load();
	});

	// While the importer is still uploading, keep the file states fresh
	$effect(() => {
		if (!cull.pendingFiles) return;
		const t = setInterval(() => cull.load(), 5000);
		return () => clearInterval(t);
	});
</script>

<svelte:window onkeydown={(e) => handleKey(e, cull, () => (help = true))} />

{#if error}
	<PageShell><Callout tone="error">{error}</Callout></PageShell>
{:else if !event || !cull.loaded}
	<PageShell size="wide">
		<Skeleton class="h-14 w-72" />
		<LoadingGrid />
	</PageShell>
{:else}
	<PageShell size="wide" class="gap-3">
		<CullHeader bind:event {cull} />
		<Toolbar {cull} onhelp={() => (help = true)} />
		<CullGrid {cull} />
	</PageShell>
	{#if cull.loupe && cull.current}<Loupe {cull} />{/if}
	<ExportDialog {event} {cull} />
	<!-- One row per bottom bar, stacked, so they can't land on each other. Above the loupe (z-50): a
	     staged share has to stay visible while you are looking at one photo. -->
	<div class="pointer-events-none fixed inset-x-0 bottom-4 z-50 grid justify-items-center gap-2 px-4">
		<StagedShareBar {cull} />
		{#if !cull.loupe && cull.picking && cull.selection.size}<SelectionBar {cull} />{/if}
	</div>
{/if}

<ShortcutsDialog bind:open={help} />
