<script lang="ts">
	import { ApiError, errorMessage } from '$lib/api/client';
	import { bytes, plural } from '$lib/format';
	import Button from '$lib/ui/Button.svelte';
	import Dialog from '$lib/ui/Dialog.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import { emptyTrash, trashSummary, type TrashOut } from './api';

	// `refreshKey` changes when something elsewhere may have moved files into or out of the trash
	let { refreshKey = 0 }: { refreshKey?: number } = $props();

	let trash = $state<TrashOut | null>(null);
	let confirming = $state(false);
	let busy = $state(false);
	let message = $state<{ tone: 'success' | 'warn' | 'error'; text: string } | null>(null);

	const load = () => trashSummary().then((t) => (trash = t), (e) => (message = { tone: 'error', text: errorMessage(e) }));
	$effect(() => {
		void refreshKey;
		load();
	});

	const purgeIn = $derived.by(() => {
		if (!trash?.purge_after) return null;
		const days = Math.ceil((new Date(trash.purge_after).getTime() - Date.now()) / 86_400_000);
		return days <= 0 ? 'today' : `in ${plural(days, 'day')}`;
	});

	async function empty() {
		if (!trash) return;
		busy = true;
		try {
			const r = await emptyTrash(trash.file_count);
			confirming = false;
			message = r.errors.length
				? { tone: 'warn', text: `Deleted ${r.deleted}; ${r.errors.length} couldn't be deleted: ${r.errors[0]}` }
				: { tone: 'success', text: `Deleted ${plural(r.deleted, 'file')} for good.` };
		} catch (e) {
			message =
				e instanceof ApiError && e.status === 409
					? { tone: 'warn', text: 'The trash changed since you looked. Check the new numbers and try again.' }
					: { tone: 'error', text: errorMessage(e) };
			if (!(e instanceof ApiError && e.status === 409)) confirming = false;
		} finally {
			busy = false;
			await load();
		}
	}
</script>

<div class="trash">
	{#if trash}
		{#if trash.file_count}
			<span>
				Trash: <b>{plural(trash.file_count, 'file')}</b> ({bytes(trash.bytes)}).
				{#if purgeIn}<span class="muted">Deleted for good {purgeIn}.</span>{/if}
			</span>
			<Button size="sm" variant="danger" onclick={() => (confirming = true)}>Empty trash now…</Button>
		{:else}
			<span class="muted">Trash is empty.</span>
		{/if}
	{/if}
</div>
{#if message}<Notice tone={message.tone} ondismiss={() => (message = null)}>{message.text}</Notice>{/if}

<Dialog bind:open={confirming} title="Empty the trash?">
	{#if trash}
		<p>
			<b>{plural(trash.file_count, 'file')}</b> ({bytes(trash.bytes)}) will be deleted from the NAS for good. This frees
			the space and can't be undone.
		</p>
		<p class="muted">
			Only culled files are in the trash. Nightly backups may still hold them for a while.
		</p>
	{/if}
	{#snippet actions()}
		<Button onclick={() => (confirming = false)}>Cancel</Button>
		<Button variant="danger" disabled={busy} onclick={empty}>{busy ? 'Deleting…' : `Delete ${trash?.file_count ?? ''} files`}</Button>
	{/snippet}
</Dialog>

<style>
	.trash {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-3);
	}
	p {
		margin: 0;
	}
</style>
