<script lang="ts">
	import FormField from '$lib/components/FormField.svelte';
	import OrDivider from '$lib/components/OrDivider.svelte';
	import * as Select from '$lib/components/ui/select';
	import NewEventForm from '$lib/events/NewEventForm.svelte';
	import { day, plural } from '$lib/format';
	import { createHubEvent, type HubEvent } from './api';

	let { events, selected = $bindable(), oncreated }: { events: HubEvent[]; selected: number | null; oncreated: (e: HubEvent) => void } =
		$props();
	const label = (e: HubEvent) => `${e.name} · ${day(e.date)} · ${plural(e.photo_count, 'photo')}`;
	const chosen = $derived(events.find((e) => e.id === selected));
</script>

<div class="grid gap-4">
	{#if events.length}
		<FormField label="Add to an existing event">
			<Select.Root type="single" value={selected === null ? '' : String(selected)} onValueChange={(v) => (selected = Number(v))}>
				<Select.Trigger class="w-full">{chosen ? label(chosen) : 'Choose…'}</Select.Trigger>
				<Select.Content>
					{#each events as e (e.id)}<Select.Item value={String(e.id)} label={label(e)}>{label(e)}</Select.Item>{/each}
				</Select.Content>
			</Select.Root>
		</FormField>
		<OrDivider label="or make a new one" />
	{/if}
	<NewEventForm submitLabel="Create and select" create={(name, date) => createHubEvent(name, date).then(oncreated)} />
</div>
