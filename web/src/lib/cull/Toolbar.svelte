<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Dialog from '$lib/ui/Dialog.svelte';
	import Toggle from '$lib/ui/Toggle.svelte';
	import type { Cull } from './cull.svelte';
	import { FILTERS, hasJpeg, isKept } from './labels';

	let { cull, onhelp }: { cull: Cull; onhelp: () => void } = $props();

	// Bulk actions act on the photos the current filter shows; the dialog states the exact count first.
	type Bulk = 'jpeg' | 'share';
	let confirming = $state<Bulk | null>(null);
	let open = $state(false);
	const toJpeg = $derived(cull.filtered.filter((p) => p.decision === 'undecided' && hasJpeg(p)).length);
	const toShare = $derived(cull.filtered.filter((p) => isKept(p) && !p.shared).length);

	function ask(kind: Bulk) {
		confirming = kind;
		open = true;
	}

	async function run() {
		open = false;
		if (confirming === 'jpeg') await cull.undecidedToJpeg();
		if (confirming === 'share') await cull.shareAllKept();
	}
</script>

<div class="toolbar">
	<div class="chips" role="tablist" aria-label="Filter">
		{#each FILTERS as f (f.id)}
			<button
				role="tab"
				class="chip"
				aria-selected={cull.filter === f.id}
				disabled={f.id !== 'all' && cull.counts[f.id] === 0}
				onclick={() => cull.setFilter(f.id)}>{f.label} <span class="n">{cull.counts[f.id]}</span></button
			>
		{/each}
	</div>
	<div class="row">
		<Button size="sm" disabled={!toJpeg} onclick={() => ask('jpeg')}>Mark {toJpeg} undecided as JPEG only</Button>
		<Button size="sm" disabled={!toShare} onclick={() => ask('share')}>Share {toShare} kept</Button>
		<span class="spacer"></span>
		<Toggle bind:checked={cull.autoAdvance} label="Advance after deciding" />
		<Button size="sm" variant="ghost" onclick={onhelp}>Shortcuts <kbd>?</kbd></Button>
	</div>
</div>

<Dialog bind:open title={confirming === 'share' ? 'Share these photos?' : 'Mark these JPEG only?'}>
	{#if confirming === 'share'}
		<p>
			<b>{toShare}</b> kept photo{toShare === 1 ? '' : 's'} in this view will become findable by anyone with
			the event's share link (by selfie or jersey number).
		</p>
	{:else}
		<p>
			<b>{toJpeg}</b> undecided photo{toJpeg === 1 ? '' : 's'} in this view will be marked JPEG only. Their RAW
			files move to the trash the next time you apply.
		</p>
	{/if}
	{#snippet actions()}
		<Button onclick={() => (open = false)}>Cancel</Button>
		<Button variant="primary" onclick={run}>{confirming === 'share' ? `Share ${toShare}` : `Mark ${toJpeg}`}</Button>
	{/snippet}
</Dialog>

<style>
	.toolbar {
		display: grid;
		gap: var(--space-2);
	}
	.chips,
	.row {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		align-items: center;
	}
	.spacer {
		flex: 1;
	}
	.chip {
		border: 1px solid var(--border);
		background: var(--surface);
		border-radius: 999px;
		padding: 3px 12px;
		cursor: pointer;
		font-size: var(--text-sm);
	}
	.chip[aria-selected='true'] {
		background: var(--text);
		color: var(--bg);
		border-color: var(--text);
	}
	.chip:disabled {
		opacity: 0.45;
		cursor: default;
	}
	.n {
		opacity: 0.65;
		margin-left: 2px;
	}
</style>
