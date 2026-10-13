<script lang="ts">
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { ApiError, errorMessage } from '$lib/api/client';
	import { bytes, plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import { emptyTrash, trashSummary, type TrashOut } from './api';

	// `refreshKey` changes when something elsewhere may have moved files into or out of the trash
	let { refreshKey = 0 }: { refreshKey?: number } = $props();

	let trash = $state<TrashOut | null>(null);
	let confirming = $state(false);
	let busy = $state(false);

	const load = () => trashSummary().then((t) => (trash = t), (e) => notify('error', errorMessage(e)));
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
			if (r.errors.length) notify('warn', `Deleted ${r.deleted}; ${r.errors.length} couldn't be deleted`, r.errors[0]);
			else notify('success', `Deleted ${plural(r.deleted, 'file')} for good.`);
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) {
				notify('warn', 'The trash changed since you looked. Check the new numbers and try again.');
			} else {
				confirming = false;
				notify('error', errorMessage(e));
			}
		} finally {
			busy = false;
			await load();
		}
	}
</script>

<div class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg border bg-card px-3 py-2 text-sm">
	<div class="flex min-w-0 flex-1 items-start gap-2">
		<Trash2 class="mt-0.5 size-4 shrink-0 text-muted-foreground" />
		{#if !trash}
			<Skeleton class="h-4 w-40" />
		{:else if trash.file_count}
			<span>
				Trash (all events): <b>{plural(trash.file_count, 'file')}</b> ({bytes(trash.bytes)}).
				{#if purgeIn}<span class="text-muted-foreground">Deleted for good {purgeIn}.</span>{/if}
			</span>
		{:else}
			<span class="text-muted-foreground">Trash is empty.</span>
		{/if}
	</div>
	{#if trash?.file_count}
		<Button size="sm" variant="destructive" onclick={() => (confirming = true)}>Empty trash now…</Button>
	{/if}
</div>

<ConfirmDialog
	bind:open={confirming}
	title="Empty the trash?"
	confirmLabel="Delete {trash?.file_count ?? ''} files"
	busyLabel="Deleting…"
	destructive
	{busy}
	onconfirm={empty}
>
	{#if trash}
		<p>
			<b class="text-foreground">{plural(trash.file_count, 'file')}</b> ({bytes(trash.bytes)}) will be deleted from the
			NAS for good. This frees the space and can't be undone.
		</p>
		<p>Only culled files are in the trash. Nightly backups may still hold them for a while.</p>
	{/if}
</ConfirmDialog>
