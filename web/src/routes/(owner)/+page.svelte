<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import EventCard from '$lib/events/EventCard.svelte';
	import NewEventForm from '$lib/events/NewEventForm.svelte';
	import { createEvent, listEvents, type EventOut } from '$lib/events/api';
	import Card from '$lib/ui/Card.svelte';
	import EmptyState from '$lib/ui/EmptyState.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';
	import TrashSummary from '$lib/trash/TrashSummary.svelte';

	let events = $state<EventOut[] | null>(null);
	let error = $state('');

	const load = () => listEvents().then((e) => (events = e), (e) => (error = errorMessage(e)));
	$effect(() => {
		load();
	});
</script>

<main class="page">
	<header>
		<h1>Events</h1>
		<TrashSummary />
	</header>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	{#if events === null}
		<Spinner />
	{:else if events.length === 0}
		<EmptyState title="No events yet">
			Create one here, or import a memory card with the import page on your Mac.
		</EmptyState>
	{:else}
		<div class="grid">
			{#each events as event (event.id)}<EventCard {event} />{/each}
		</div>
	{/if}
	<Card title="New event">
		<NewEventForm create={(name, date) => createEvent(name, date).then(load)} />
	</Card>
</main>

<style>
	header {
		display: grid;
		gap: var(--space-2);
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
		gap: var(--space-4);
	}
</style>
