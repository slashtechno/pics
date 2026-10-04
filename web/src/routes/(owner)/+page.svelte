<script lang="ts">
	import CalendarPlus from '@lucide/svelte/icons/calendar-plus';
	import Plus from '@lucide/svelte/icons/plus';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Dialog from '$lib/components/ui/dialog';
	import EventCard from '$lib/events/EventCard.svelte';
	import NewEventForm from '$lib/events/NewEventForm.svelte';
	import { createEvent, listDeletedEvents, listEvents, restoreEvent, type EventOut } from '$lib/events/api';
	import TrashSummary from '$lib/trash/TrashSummary.svelte';

	let events = $state<EventOut[] | null>(null);
	let deleted = $state<EventOut[] | null>(null);
	let error = $state('');
	let creating = $state(false);

	const load = () => {
		listEvents().then((e) => (events = e), (e) => (error = errorMessage(e)));
		listDeletedEvents().then((all) => (deleted = all.filter((e) => e.deleted)), (e) => (error ||= errorMessage(e)));
	};

	async function restore(id: number) {
		error = '';
		try {
			await restoreEvent(id);
			load();
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		load();
	});
</script>

<PageShell>
	<PageHeader title="Events">
		{#snippet actions()}
			<Button onclick={() => (creating = true)}><Plus />New event</Button>
		{/snippet}
	</PageHeader>
	<TrashSummary />
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	{#if events === null && !error}
		<LoadingList rows={3} class="h-28" />
	{:else if events?.length === 0}
		<EmptyState title="No events yet" icon={CalendarPlus}>
			Create one here, or import a memory card with the import page on your Mac.
			{#snippet action()}
				<Button onclick={() => (creating = true)}><Plus />Create your first event</Button>
			{/snippet}
		</EmptyState>
	{:else if events}
		<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
			{#each events as event (event.id)}<EventCard {event} ondeleted={load} />{/each}
		</div>
	{/if}
	{#if deleted?.length}
		<section class="mt-8">
			<h2 class="mb-2 text-sm font-medium text-muted-foreground">Deleted — files waiting in the trash</h2>
			<div class="grid gap-2">
				{#each deleted as event (event.id)}
					<div class="flex items-center justify-between gap-3 rounded-lg border border-dashed px-3 py-2 text-sm">
						<span class="truncate text-muted-foreground">{event.name} · {event.photo_count} photos — deleted for good when the trash empties</span>
						<Button variant="outline" size="sm" onclick={() => restore(event.id)}>Restore</Button>
					</div>
				{/each}
			</div>
		</section>
	{/if}
</PageShell>

<Dialog.Root bind:open={creating}>
	<Dialog.Content>
		<Dialog.Header><Dialog.Title>New event</Dialog.Title></Dialog.Header>
		<NewEventForm create={(name, date) => createEvent(name, date).then(load).then(() => (creating = false))} />
	</Dialog.Content>
</Dialog.Root>
