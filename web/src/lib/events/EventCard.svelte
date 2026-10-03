<script lang="ts">
	import { day } from '$lib/format';
	import Badge from '$lib/ui/Badge.svelte';
	import type { EventOut } from './api';

	let { event }: { event: EventOut } = $props();
</script>

<a class="event" href="/events/{event.id}">
	<div class="top">
		<h3>{event.name}</h3>
		{#if event.link_active}<Badge color="var(--shared)">Share link on</Badge>{/if}
	</div>
	<div class="muted">{day(event.date)}</div>
	<div class="counts">
		<span><b>{event.photo_count}</b> photos</span>
		<span><b>{event.undecided_count}</b> undecided</span>
		<span><b>{event.shared_count}</b> shared</span>
	</div>
</a>

<style>
	.event {
		display: grid;
		gap: var(--space-1);
		padding: var(--space-4);
		border: 1px solid var(--border);
		border-radius: var(--radius-lg);
		background: var(--surface);
		color: inherit;
		text-decoration: none;
		box-shadow: var(--shadow);
		transition: border-color 0.1s;
	}
	.event:hover,
	.event:focus-visible {
		border-color: var(--accent);
	}
	.top {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-2);
	}
	h3 {
		font-size: var(--text-lg);
	}
	.counts {
		display: flex;
		gap: var(--space-4);
		font-size: var(--text-sm);
		color: var(--muted);
		margin-top: var(--space-2);
	}
	.counts b {
		color: var(--text);
	}
</style>
