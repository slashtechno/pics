<script lang="ts">
	import { ApiError, errorMessage } from '$lib/api/client';
	import { bytes, plural } from '$lib/format';
	import Button from '$lib/ui/Button.svelte';
	import Card from '$lib/ui/Card.svelte';
	import Dialog from '$lib/ui/Dialog.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import { applyPlan, getPlan, type PlanOut } from './api';
	import type { Cull } from './cull.svelte';
	import TrashSummary from '$lib/trash/TrashSummary.svelte';

	let { cull }: { cull: Cull } = $props();

	let plan = $state<PlanOut | null>(null);
	let confirming = $state(false);
	let busy = $state(false);
	let result = $state<{ tone: 'success' | 'warn' | 'error'; text: string; errors: string[] } | null>(null);
	let applied = $state(0); // bumps the trash summary after each apply

	const refresh = () => getPlan(cull.eventId).then((p) => (plan = p), (e) => cull.say('error', errorMessage(e)));

	// Re-plan whenever decisions change (debounced, so fast culling doesn't flood the server)
	$effect(() => {
		void cull.photos.map((p) => p.decision + p.files.map((f) => f.state).join());
		const t = setTimeout(refresh, 600);
		return () => clearTimeout(t);
	});

	const nothing = $derived(!plan || (plan.trash_count === 0 && plan.restore_count === 0));
	const summary = $derived.by(() => {
		if (!plan || nothing) return 'Nothing to move.';
		const parts = [];
		if (plan.trash_count) parts.push(`Move ${plural(plan.trash_count, 'file')} (${bytes(plan.trash_bytes)}) to trash`);
		if (plan.restore_count) parts.push(`restore ${plural(plan.restore_count, 'file')} from trash`);
		const text = parts.join(', ');
		return text[0].toUpperCase() + text.slice(1) + '.';
	});

	async function apply() {
		if (!plan) return;
		busy = true;
		try {
			const r = await applyPlan(cull.eventId, plan);
			confirming = false;
			result = {
				tone: r.errors.length ? 'warn' : 'success',
				text:
					[r.trashed && `Moved ${plural(r.trashed, 'file')} to trash.`, r.restored && `Restored ${plural(r.restored, 'file')}.`]
						.filter(Boolean)
						.join(' ') || 'Nothing changed.',
				errors: r.errors
			};
			applied++;
			await cull.load();
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) {
				result = { tone: 'warn', text: 'Decisions changed while you were reviewing. Check the new numbers.', errors: [] };
			} else {
				confirming = false;
				result = { tone: 'error', text: errorMessage(e), errors: [] };
			}
		} finally {
			busy = false;
			await refresh();
		}
	}
</script>

<Card title="Free up space">
	{#if plan}
		<p class="line">
			{summary}
			{#if plan.waiting}<span class="muted">{plan.waiting} still uploading (handled next time).</span>{/if}
		</p>
	{/if}
	<div><Button variant="primary" size="sm" disabled={nothing} onclick={() => (confirming = true)}>Review and apply…</Button></div>
	{#if result}
		<Notice tone={result.tone} ondismiss={() => (result = null)}>
			{result.text}
			{#each result.errors as err (err)}<div class="err">{err}</div>{/each}
			{#if result.tone !== 'error'}
				<div class="muted">Space is freed when the trash empties: automatically after the grace period, or with Empty trash now.</div>
			{/if}
		</Notice>
	{/if}
	<TrashSummary refreshKey={applied} />
</Card>

<Dialog bind:open={confirming} title="Apply your decisions?">
	{#if plan}
		<ul>
			{#if plan.trash_count}<li><b>{plural(plan.trash_count, 'file')}</b> ({bytes(plan.trash_bytes)}) move to the trash: RAWs of JPEG-only photos, JPEGs of RAW-only photos, and both files of rejects.</li>{/if}
			{#if plan.restore_count}<li><b>{plan.restore_count}</b> come back out of the trash (you changed your mind).</li>{/if}
		</ul>
		<p class="muted">Nothing is deleted yet. Until the trash empties, undo by changing a decision and applying again.</p>
	{/if}
	{#snippet actions()}
		<Button onclick={() => (confirming = false)}>Cancel</Button>
		<Button variant="danger" disabled={busy} onclick={apply}>{busy ? 'Moving…' : 'Move files'}</Button>
	{/snippet}
</Dialog>

<style>
	.line {
		margin: 0;
	}
	.err {
		font-family: var(--mono);
		font-size: var(--text-sm);
	}
	ul {
		margin: 0;
		padding-left: 1.2em;
		display: grid;
		gap: var(--space-2);
	}
</style>
