<script lang="ts">
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { errorMessage } from '$lib/api/client';
	import { plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import { dropPending, pendingForecast, type PendingForecast } from '$lib/events/api';

	/** The "forget the unfinished uploads" confirm dialog: shows what the NAS already has, then drops the rest. */
	let {
		open = $bindable(false),
		eventId,
		reload,
		refresh
	}: {
		open?: boolean;
		eventId: number;
		/** Re-read the photos once the uploads are forgotten. */
		reload: () => Promise<void>;
		/** Re-read the apply plan, whatever the outcome. */
		refresh: () => Promise<unknown>;
	} = $props();

	let busy = $state(false);
	let forecast = $state<PendingForecast | null>(null);
	let forecastError = $state('');

	$effect(() => {
		if (!open) return;
		forecast = null;
		forecastError = '';
		pendingForecast(eventId).then(
			(f) => (forecast = f),
			(e) => (forecastError = errorMessage(e))
		);
	});

	async function forget() {
		busy = true;
		try {
			const r = await dropPending(eventId);
			if (r.event_gone) notify('warn', 'Nothing was left in the event; it is gone.');
			else notify('success', `Forgot ${plural(r.dropped_files, 'unfinished upload')}.`);
			await reload();
			open = false;
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
			await refresh();
		}
	}
</script>

<ConfirmDialog
	bind:open
	title="Forget the unfinished uploads?"
	confirmLabel="Forget them"
	destructive
	{busy}
	confirmDisabled={!forecast}
	onconfirm={forget}
>
	{#if forecastError}
		<p class="text-destructive">Couldn't check what's on the NAS: {forecastError}</p>
	{:else if forecast}
		{#if forecast.arrived}
			<p>{plural(forecast.arrived, 'upload')} already in the event's folder — kept, and marked uploaded.</p>
		{/if}
		{#if forecast.doomed.length}
			<p class="font-medium text-destructive">
				{plural(forecast.doomed.length, 'photo')} would be left with no file at all and go entirely:
				<span class="font-mono text-xs">{forecast.doomed.join(', ')}</span>
			</p>
		{/if}
		<p>
			A future run of the same folder uploads the forgotten ones again like new files. Stop the import first
			if it's still running.
		</p>
	{:else}
		<p>Checking what's on the NAS…</p>
	{/if}
</ConfirmDialog>
