<script lang="ts">
	import { page } from '$app/state';
	import { errorMessage } from '$lib/api/client';
	import ApplyPanel from '$lib/cull/ApplyPanel.svelte';
	import { Cull } from '$lib/cull/cull.svelte';
	import CullHeader from '$lib/cull/CullHeader.svelte';
	import { handleKey } from '$lib/cull/keyboard';
	import { isVisibleToStrangers } from '$lib/cull/labels';
	import Loupe from '$lib/cull/Loupe.svelte';
	import PhotoGrid from '$lib/cull/PhotoGrid.svelte';
	import ShortcutsDialog from '$lib/cull/ShortcutsDialog.svelte';
	import Toolbar from '$lib/cull/Toolbar.svelte';
	import { getEvent, type EventOut } from '$lib/events/api';
	import SharePanel from '$lib/events/SharePanel.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';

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
	<main class="page"><Notice tone="error">{error}</Notice></main>
{:else if !event || !cull.loaded}
	<main class="page"><Spinner /></main>
{:else}
	<div class="layout">
		<main>
			<CullHeader {event} {cull} />
			{#if cull.notice}
				<Notice tone={cull.notice.tone} ondismiss={() => (cull.notice = null)}>{cull.notice.text}</Notice>
			{/if}
			<Toolbar {cull} onhelp={() => (help = true)} />
			<PhotoGrid {cull} />
		</main>
		<aside>
			<SharePanel bind:event sharedCount={cull.photos.filter(isVisibleToStrangers).length} total={cull.photos.length} />
			<ApplyPanel {cull} />
		</aside>
	</div>
	{#if cull.loupe && cull.current}<Loupe {cull} />{/if}
{/if}

<ShortcutsDialog bind:open={help} />

<style>
	.layout {
		display: grid;
		grid-template-columns: 1fr 320px;
		gap: var(--space-4);
		padding: var(--space-4);
		align-items: start;
	}
	main {
		display: grid;
		gap: var(--space-3);
		min-width: 0;
	}
	aside {
		display: grid;
		gap: var(--space-4);
		position: sticky;
		top: 64px;
	}
	@media (max-width: 900px) {
		.layout {
			grid-template-columns: 1fr;
		}
		aside {
			position: static;
		}
	}
</style>
