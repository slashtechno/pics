<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import { listSecurityEvents, type SecurityEventOut } from '$lib/security/api';
	import SecurityTable from '$lib/security/SecurityTable.svelte';
	import EmptyState from '$lib/ui/EmptyState.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';

	let events = $state<SecurityEventOut[] | null>(null);
	let error = $state('');

	$effect(() => {
		listSecurityEvents().then((e) => (events = e), (e) => (error = errorMessage(e)));
	});
</script>

<main class="page">
	<div>
		<h1>Security</h1>
		<p class="muted">
			Logins, blocked requests, searches and downloads from the last 180 days. Rows marked “alert” also push a
			notification when alerts are set up. Failed logins, link guessing and bulk downloads alert once they pass a
			threshold.
		</p>
	</div>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	{#if events === null}
		<Spinner />
	{:else if events.length === 0}
		<EmptyState title="Nothing recorded yet" />
	{:else}
		<SecurityTable {events} />
	{/if}
</main>
