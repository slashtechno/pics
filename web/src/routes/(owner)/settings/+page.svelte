<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { getSettings, type RuntimeSettings } from '$lib/settings/api';
	import SettingsForm from '$lib/settings/SettingsForm.svelte';
	import { DRAFT_KEY, openingValue, parseDraft } from '$lib/settings/draft';
	import { forget, recall, remember } from '$lib/session';
	import { notify } from '$lib/toast';

	let settings = $state<RuntimeSettings | null>(null);
	let error = $state('');

	let onServer = $state(''); // what the server has, as text: the form is a draft while it differs

	$effect(() => {
		getSettings().then(
			(s) => {
				onServer = JSON.stringify(s);
				const opened = openingValue(s, recall(DRAFT_KEY, parseDraft)); // a reload keeps what you had typed
				settings = opened.value;
				if (opened.restored) notify('info', 'Restored your unsaved edits');
			},
			(e) => (error = errorMessage(e))
		);
	});

	$effect(() => {
		if (!settings || !onServer) return;
		if (JSON.stringify(settings) === onServer) forget(DRAFT_KEY);
		else remember(DRAFT_KEY, settings);
	});
</script>

<PageShell size="form">
	<PageHeader
		title="Settings"
		description="Watermark, download credits, and how long things are kept. The hub applies them without a restart."
	/>
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	{#if settings === null && !error}
		<LoadingList rows={2} class="h-32" />
	{:else if settings}
		<SettingsForm bind:value={settings} onsaved={(s) => (onServer = JSON.stringify(s))} />
	{/if}
</PageShell>