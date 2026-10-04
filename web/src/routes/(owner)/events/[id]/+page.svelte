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
	import PhotoGrid from '$lib/cull/PhotoGrid.svelte';
	import SelectionBar from '$lib/cull/SelectionBar.svelte';
	import ShortcutsDialog from '$lib/cull/ShortcutsDialog.svelte';
	import StagedShareBar from '$lib/cull/StagedShareBar.svelte';
	import Toolbar from '$lib/cull/Toolbar.svelte';
	import { getEvent, type EventOut } from '$lib/events/api';

	const id = Number(page.params.id);
	const cull = new Cull(id);
	let event = $state<EventOut | null>(null);
	let error = $state('');
	let help = $state(false);

	$effect(() => {
		getEvent(id).then((e) => (event = e), (e) => (error = errorMessage(e)));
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
		<PhotoGrid {cull} />
	</PageShell>
	{#if cull.loupe && cull.current}<Loupe {cull} />{/if}
	{#if cull.picking && cull.selection.size}<SelectionBar {cull} {event} />{/if}
	<StagedShareBar {cull} />
{/if}

<ShortcutsDialog bind:open={help} />
