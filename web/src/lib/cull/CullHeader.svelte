<script lang="ts">
	import type { EventOut } from '$lib/events/api';
	import { day, plural } from '$lib/format';
	import Spinner from '$lib/ui/Spinner.svelte';
	import type { Cull } from './cull.svelte';

	let { event, cull }: { event: EventOut; cull: Cull } = $props();
</script>

<header>
	<div>
		<h1>{event.name}</h1>
		<div class="muted">{day(event.date)} · {plural(cull.photos.length, 'photo')} · {cull.counts.undecided} undecided</div>
	</div>
	{#if cull.pendingFiles}
		<div class="uploading"><Spinner /> Uploading {plural(cull.pendingFiles, 'file')} to the NAS…</div>
	{/if}
</header>

<style>
	header {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: var(--space-3);
		flex-wrap: wrap;
	}
	h1 {
		font-size: var(--text-xl);
	}
	.uploading {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
		color: var(--muted);
	}
</style>
