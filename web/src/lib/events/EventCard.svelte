<script lang="ts">
	import * as Card from '$lib/components/ui/card';
	import Pill from '$lib/components/Pill.svelte';
	import StatCard from '$lib/components/StatCard.svelte';
	import { day } from '$lib/format';
	import type { EventOut } from './api';

	let { event }: { event: EventOut } = $props();
</script>

<a
	href="/events/{event.id}"
	class="group rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
>
	<Card.Root class="h-full transition-shadow group-hover:ring-foreground/25">
		<Card.Header>
			<Card.Title class="truncate text-base">{event.name}</Card.Title>
			<Card.Description>{day(event.date)}</Card.Description>
			{#if event.link_active}
				<Card.Action><Pill dot="bg-shared">Share link on</Pill></Card.Action>
			{/if}
		</Card.Header>
		<Card.Content class="flex gap-6">
			<StatCard label="photos" value={event.photo_count} />
			<StatCard label="undecided" value={event.undecided_count} />
			<StatCard label="shared" value={event.shared_count} />
		</Card.Content>
	</Card.Root>
</a>
