<script lang="ts">
	import HardDrive from '@lucide/svelte/icons/hard-drive';
	import Callout from '$lib/components/Callout.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as Sheet from '$lib/components/ui/sheet';
	import { onMount } from 'svelte';
	import { ApiError, errorMessage } from '$lib/api/client';
	import { bytes, plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import ForgetUploads from './ForgetUploads.svelte';
	import OperationProgress from '$lib/trash/OperationProgress.svelte';
	import { isOp, outcome } from '$lib/trash/ops';
	import { fileOps } from '$lib/trash/ops.svelte';
	import TrashSummary from '$lib/trash/TrashSummary.svelte';
	import { applyPlan, getPlan, thumbUrl, type PlanOut } from './api';
	import type { Cull } from './cull.svelte';
	import { leaveInTrashDecision } from './labels';

	let { cull }: { cull: Cull } = $props();

	let plan = $state<PlanOut | null>(null);
	let confirming = $state(false);
	let forgetting = $state(false);
	let dismissed = $state(0); // the id of the last result whose errors the owner closed
	let applied = $state(0); // bumps the trash summary after each apply

	// What this event's last apply did (until the hub restarts), so a reloaded tab still shows the result.
	const last = $derived(isOp(fileOps.op, 'apply', cull.eventId) && !fileOps.op.running ? fileOps.op : null);
	const mine = $derived(isOp(fileOps.op, 'apply', cull.eventId) && fileOps.op.running ? fileOps.op : null);

	// The plan shown is the one the server counted after your latest edit landed. Until then Apply stays off: confirming
	// an older plan is a stale-counts refusal the owner caused themselves.
	let stale = $state(false);
	let reads = 0;
	async function refresh() {
		const mine = ++reads;
		await cull.settled(); // an edit still in flight would not be in what the server counts
		try {
			const fresh = await getPlan(cull.eventId);
			if (mine === reads) plan = fresh;
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			if (mine === reads) stale = false;
		}
	}

	onMount(fileOps.refresh);
	$effect(() =>
		fileOps.onFinish(() => {
			applied++;
			cull.filesMoved();
			void cull.load();
			void refresh();
		})
	);

	// Re-plan whenever decisions change (debounced, so fast culling doesn't flood the server)
	$effect(() => {
		void cull.photos.map((p) => p.decision + p.files.map((f) => f.state).join());
		stale = true;
		reads++; // a plan still in flight predates this edit: it must not clear `stale`
		const t = setTimeout(refresh, 600);
		return () => clearTimeout(t);
	});

	// The photos whose files come back on apply. The server decides which (`make_plan`); this only looks them up.
	// A photo already put back (Leave in trash) drops out at once instead of waiting for the next plan.
	const coming = $derived(plan ? cull.photos.filter((p) => plan!.restoring.includes(p.id) && p.decision !== leaveInTrashDecision(p)) : []);
	const nothing = $derived(!plan || (plan.trash_count === 0 && plan.restore_count === 0));
	const pending = $derived(plan ? plan.trash_count + plan.restore_count : 0);
	const summary = $derived.by(() => {
		if (!plan || nothing) return '';
		const parts = [];
		if (plan.trash_count) parts.push(`Move ${plural(plan.trash_count, 'file')} (${bytes(plan.trash_bytes)}) to trash`);
		if (plan.restore_count) parts.push(`restore ${plural(plan.restore_count, 'file')} from trash`);
		const text = parts.join(', ');
		return text[0].toUpperCase() + text.slice(1);
	});

	async function apply() {
		if (!plan) return;
		try {
			await fileOps.start(() => applyPlan(cull.eventId, plan!));
			confirming = false;
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) notify('warn', e.detail);
			else {
				confirming = false;
				notify('error', errorMessage(e));
			}
		} finally {
			await refresh();
		}
	}
</script>

<Sheet.Root>
	<Sheet.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="outline">
				<HardDrive />Apply decisions
				{#if mine}<Badge>{mine.done}/{mine.total}</Badge>{:else if pending}<Badge>{pending}</Badge>{/if}
			</Button>
		{/snippet}
	</Sheet.Trigger>
	<Sheet.Content side="right" class="data-[side=right]:w-full sm:max-w-md">
		<Sheet.Header>
			<Sheet.Title>Apply decisions</Sheet.Title>
			<Sheet.Description>
				Culled files move to the trash first. They are deleted for good when the trash empties. To get one back,
				restore it (under the In trash filter) and apply again; until then it is listed here, where you can leave it in the trash.
			</Sheet.Description>
		</Sheet.Header>
		<div class="grid content-start gap-4 overflow-y-auto px-4 pb-4">
			{#if plan && plan.waiting}
				<div class="rounded-lg border border-dashed px-3 py-2 text-sm text-muted-foreground">
					{plural(plan.waiting, 'file')} still uploading. A stopped or crashed import
					waits here for its next run — or forget those uploads and they're re-imported like new files later.
					<div class="mt-1.5">
						<Button variant="outline" size="sm" onclick={() => (forgetting = true)}>
							Forget the {plural(plan.waiting, 'unfinished upload')}…
						</Button>
					</div>
				</div>
			{/if}
			<OperationProgress />
			<div>
				<Button disabled={nothing || fileOps.busy} onclick={() => (confirming = true)}>
					{#if !plan || nothing}
						Nothing to move
					{:else}
						Apply — {summary}
					{/if}
				</Button>
			</div>
			{#if coming.length}
				<div class="grid gap-2">
					<div class="flex items-center justify-between gap-2">
						<h3 class="text-sm font-medium">Coming back ({coming.length})</h3>
						{#if coming.length > 1}
							<Button variant="ghost" size="sm" onclick={() => cull.leaveInTrash(coming)}>Leave all in trash</Button>
						{/if}
					</div>
					<ul class="grid max-h-60 gap-1 overflow-y-auto">
						{#each coming as p (p.id)}
							<li class="flex items-center gap-2 text-sm">
								<img src={thumbUrl(p.id, p.preview_rev)} alt="" class="h-9 w-12 shrink-0 rounded object-cover" />
								<span class="min-w-0 flex-1 truncate font-mono">{p.stem}</span>
								<Button variant="outline" size="sm" onclick={() => cull.leaveInTrash([p])}>Leave in trash</Button>
							</li>
						{/each}
					</ul>
				</div>
			{/if}
			{#if last}
				{#if last.errors.length && dismissed !== last.id}
					<Callout tone="warn" title="Some files couldn't be moved" ondismiss={() => (dismissed = last.id)}>
						{#each last.errors as err (err)}<div class="font-mono text-xs">{err}</div>{/each}
					</Callout>
				{:else}
					<p class="text-sm text-muted-foreground">Last apply: {outcome(last).text}</p>
				{/if}
			{/if}
			<TrashSummary refreshKey={applied} />
		</div>
	</Sheet.Content>
</Sheet.Root>

<ConfirmDialog bind:open={confirming} title="Apply your decisions?" confirmLabel="Move files" busyLabel="Moving…" destructive busy={fileOps.busy} confirmDisabled={stale} onconfirm={apply}>
	{#if plan}
		<ul class="grid list-disc gap-2 pl-5">
			{#if plan.trash_count}
				<li>
					<b class="text-foreground">{plural(plan.trash_count, 'file')}</b> ({bytes(plan.trash_bytes)}) move to the
					trash: RAWs of JPEG-only photos, JPEGs of RAW-only photos, and every file of rejects.
				</li>
			{/if}
			{#if plan.restore_count}
				<li><b class="text-foreground">{plan.restore_count}</b> come back out of the trash (you changed your mind).</li>
			{/if}
		</ul>
		<p>Nothing is deleted yet. Until the trash empties, undo by changing a decision and applying again.</p>
	{/if}
</ConfirmDialog>

<ForgetUploads bind:open={forgetting} eventId={cull.eventId} reload={() => cull.load()} {refresh} />
