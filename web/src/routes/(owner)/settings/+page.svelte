<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { getSettings, type RuntimeSettings } from '$lib/settings/api';
	import SettingsForm from '$lib/settings/SettingsForm.svelte';

	let settings = $state<RuntimeSettings | null>(null);
	let error = $state('');

	$effect(() => {
		getSettings().then((s) => (settings = s), (e) => (error = errorMessage(e)));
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
		<SettingsForm bind:value={settings} />
	{/if}
</PageShell>