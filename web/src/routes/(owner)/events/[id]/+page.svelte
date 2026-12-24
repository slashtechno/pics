<script lang="ts">
	import { beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingGrid from '$lib/components/LoadingGrid.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { Button } from '$lib/components/ui/button';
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
	import { ViewerHistory } from '$lib/viewer/history';
	import { parseResume, resumeKey } from '$lib/cull/resume';
	import { recall, remember } from '$lib/session';

	const id = Number(page.params.id);
	const cull = new Cull(id);
	let event = $state<EventOut | null>(null);
	let error = $state('');
	let help = $state(false);

	async function readEvent() {
		try {
			const e = await getEvent(id);
			event = e;
			cull.coverFrom(e.cover, e.cover_picked);
			cull.defaultSort = e.sort;
		} catch (e) {
			if (event) notify('error', "Couldn't refresh the event", errorMessage(e)); // keep the screen that is up
			else error = errorMessage(e);
		}
	}

	/** The `c` key: pick the cover, or hand the choice back to the event (cover_photo_id 0 = automatic). */
	async function setCover(photoId: number | null) {
		try {
			const updated = await updateEvent(id, { cover_photo_id: photoId ?? 0 });
			event = updated;
			cull.coverFrom(updated.cover, updated.cover_picked);
			notify('success', photoId === null ? 'Cover back to the event’s own choice' : 'Cover set');
		} catch (e) {
			notify('error', 'Could not set the cover', errorMessage(e));
		}
	}
	cull.onCover = setCover;
	cull.onEventEdited = readEvent;

	// A reload or closed tab puts you back where you were: the photo you left off at, filters, an open loupe, a picked set,
	// staged shares. `ready` holds the saving back until that is done, or the first empty screen would overwrite it.
	let ready = $state(false);
	async function open() {
		error = cull.loadError = '';
		const saved = recall(resumeKey(id), parseResume);
		if (saved?.sort) cull.sortOrder = saved.sort;
		await readEvent(); // first: it says which order to ask for the photos in
		if (!event) return;
		await cull.load();
		if (!cull.loaded) return; // the read failed: saving now would overwrite what was remembered with an empty screen
		if (saved && saved.folder === event.folder) cull.restore(saved); // not another event that was given this id later
		if (cull.loupe) viewerHistory.adopt(); // the reload kept the entry the loupe pushed
		ready = true;
	}
	onMount(open);
	$effect(() => {
		if (ready && event) remember(resumeKey(id), cull.snapshot(event.folder));
	});

	// Staged sharing is remembered per tab, so it survives moving around the app but not a closed tab. The browser asks
	// then (and on a reload, which it can't tell apart).
	beforeNavigate((nav) => {
		if (nav.type === 'leave' && cull.stagedShared.size) nav.cancel();
	});

	// Back closes the loupe instead of leaving the event.
	const viewerHistory = new ViewerHistory(() => cull.closeLoupe());
	$effect(() => {
		if (cull.loupe) viewerHistory.show();
		else viewerHistory.hide();
	});

	// While the importer is still uploading, keep the file states fresh
	$effect(() => {
		if (!cull.pendingFiles) return;
		const t = setInterval(() => cull.load(), 5000);
		return () => clearInterval(t);
	});
</script>

<svelte:window
	onkeydown={(e) => handleKey(e, cull, () => (help = true))}
	onpopstate={() => viewerHistory.popped()}
/>

{#if error || cull.loadError}
	<PageShell>
		<Callout tone="error" title="Couldn't load this event">
			<p>{error || cull.loadError}</p>
			<Button variant="outline" size="sm" class="mt-2" onclick={open}>Try again</Button>
		</Callout>
	</PageShell>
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
	<div data-keep-interactive class="pointer-events-none fixed inset-x-0 bottom-4 z-50 grid justify-items-center gap-2 px-4">
		<StagedShareBar {cull} />
		{#if !cull.loupe && cull.picking && cull.selection.size}<SelectionBar {cull} />{/if}
	</div>
{/if}

<ShortcutsDialog bind:open={help} />
