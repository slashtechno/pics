<script lang="ts">
	import NewEventForm from '$lib/events/NewEventForm.svelte';
	import { day } from '$lib/format';
	import Field from '$lib/ui/Field.svelte';
	import { createHubEvent, type HubEvent } from './api';

	let { events, selected = $bindable(), oncreated }: { events: HubEvent[]; selected: number | null; oncreated: (e: HubEvent) => void } =
		$props();
</script>

<div class="events">
	{#if events.length}
		<Field label="Add to an existing event">
			<select bind:value={selected}>
				<option value={null}>Choose…</option>
				{#each events as e (e.id)}<option value={e.id}>{e.name} · {day(e.date)} · {e.photo_count} photos</option>{/each}
			</select>
		</Field>
		<p class="muted">or make a new one:</p>
	{/if}
	<NewEventForm submitLabel="Create and select" create={(name, date) => createHubEvent(name, date).then(oncreated)} />
</div>

<style>
	.events {
		display: grid;
		gap: var(--space-3);
	}
	p {
		margin: 0;
	}
</style>
