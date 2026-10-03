<script lang="ts">
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { listSecurityEvents, type SecurityEventOut } from '$lib/security/api';
	import SecurityTable from '$lib/security/SecurityTable.svelte';

	let events = $state<SecurityEventOut[] | null>(null);
	let error = $state('');

	$effect(() => {
		listSecurityEvents().then((e) => (events = e), (e) => (error = errorMessage(e)));
	});
</script>

<PageShell>
	<PageHeader
		title="Security"
		description="Logins, blocked requests, searches and downloads from the last 180 days. Rows marked “alert” also push a notification when alerts are set up. Failed logins, link guessing and bulk downloads alert once they pass a threshold."
	/>
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	{#if events === null && !error}
		<LoadingList rows={6} class="h-10" />
	{:else if events?.length === 0}
		<EmptyState title="Nothing recorded yet" icon={ShieldCheck}>Logins, searches and downloads will show up here.</EmptyState>
	{:else if events}
		<SecurityTable {events} />
	{/if}
</PageShell>
