<script lang="ts">
	import Images from '@lucide/svelte/icons/images';
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import * as Card from '$lib/components/ui/card';
	import Pill from '$lib/components/Pill.svelte';
	import StatCard from '$lib/components/StatCard.svelte';
	import { day } from '$lib/format';
	import DeleteEventDialog from './DeleteEventDialog.svelte';
	import { coverUrl, type EventOut } from './api';

	let { event, ondeleted }: { event: EventOut; ondeleted?: () => void } = $props();
</script>

<Card.Root class="group relative h-full transition-shadow group-hover:ring-foreground/25">
	<!-- The whole card is the link (a stretched one that sits behind the Action buttons). -->
	<a
		href="/events/{event.id}"
		class="absolute inset-0 rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
		aria-label="Open {event.name}"
	></a>
	<Card.Header>
		<Card.Title class="truncate text-base">{event.name}</Card.Title>
		<Card.Description>{day(event.date)}</Card.Description>
		<Card.Action class="relative z-10 flex items-center gap-1.5">
			{#if event.visibility !== 'private'}<Pill dot="bg-shared">{event.visibility}</Pill>{/if}
			<DeleteEventDialog {event} ondeleted={() => ondeleted?.()} />
		</Card.Action>
	</Card.Header>
	<Card.Content class="flex items-center gap-5">
		{#if event.cover}
			<img src={coverUrl(event.cover)} alt="" class="size-16 shrink-0 rounded-lg object-cover ring-1 ring-border" />
		{:else}
			<div class="flex size-16 shrink-0 items-center justify-center rounded-lg border border-dashed text-muted-foreground">
				<Images class="size-5" />
			</div>
		{/if}
		<div class="flex gap-6">
			<StatCard label="photos" value={event.photo_count} />
			<StatCard label="undecided" value={event.undecided_count} />
			<StatCard label="shared" value={event.shared_count} />
		</div>
	</Card.Content>
</Card.Root>