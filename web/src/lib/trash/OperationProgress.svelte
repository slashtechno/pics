<script lang="ts">
	import ProgressRow from '$lib/components/ProgressRow.svelte';
	import { progressLabel, type Kind } from './ops';
	import { fileOps } from './ops.svelte';

	// The running operation's bar, wherever the owner happens to be. `kinds` limits it to the ones that matter here.
	let { kinds }: { kinds?: Kind[] } = $props();
	const op = $derived(fileOps.op?.running && (!kinds || kinds.includes(fileOps.op.kind)) ? fileOps.op : null);
</script>

{#if op}
	<div class="rounded-lg border bg-card px-3 py-2" role="status">
		<ProgressRow value={op.done} max={op.total} label="{progressLabel(op)}…" />
		<p class="mt-1 text-xs text-muted-foreground">Safe to close this page: it carries on, and shows here when you come back.</p>
	</div>
{/if}
