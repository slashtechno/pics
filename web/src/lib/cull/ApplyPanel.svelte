<script lang="ts">
	import HardDrive from '@lucide/svelte/icons/hard-drive';
	import Callout from '$lib/components/Callout.svelte';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Badge } from '$lib/components/ui/badge';
	import { Button } from '$lib/components/ui/button';
	import * as Sheet from '$lib/components/ui/sheet';
	import { ApiError, errorMessage } from '$lib/api/client';
	import { bytes, plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import { dropPending, pendingForecast, type PendingForecast } from '$lib/events/api';
	import TrashSummary from '$lib/trash/TrashSummary.svelte';
	import { applyPlan, getPlan, type PlanOut } from './api';
	import type { Cull } from './cull.svelte';

	let { cull }: { cull: Cull } = $props();

	let plan = $state<PlanOut | null>(null);
	let confirming = $state(false);
	let forgetting = $state(false);
	let forecast = $state<PendingForecast | null>(null);
	let forecastError = $state('');

	$effect(() => {
		if (!forgetting) return;
		forecast = null;
		forecastError = '';
		pendingForecast(cull.eventId).then(
			(f) => (forecast = f),
			(e) => (forecastError = errorMessage(e))
		);
	});
	let busy = $state(false);
	let errors = $state<string[]>([]);
	let applied = $state(0); // bumps the trash summary after each apply

	const refresh = () => getPlan(cull.eventId).then((p) => (plan = p), (e) => notify('error', errorMessage(e)));

	// Re-plan whenever decisions change (debounced, so fast culling doesn't flood the server)
	$effect(() => {
		void cull.photos.map((p) => p.decision + p.files.map((f) => f.state).join());
		const t = setTimeout(refresh, 600);
		return () => clearTimeout(t);
	});

	async function forget() {
		if (!plan) return;
		busy = true;
		try {
			const r = await dropPending(cull.eventId);
			if (r.event_gone) notify('warn', 'Nothing was left in the event; it is gone.');
			else notify('success', `Forgot ${plural(r.dropped_files, 'unfinished upload')}.`);
			await cull.load();
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
			await refresh();
		}
	}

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
		busy = true;
		try {
			const r = await applyPlan(cull.eventId, plan);
			confirming = false;
			errors = r.errors;
			const text =
				[r.trashed && `Moved ${plural(r.trashed, 'file')} to trash.`, r.restored && `Restored ${plural(r.restored, 'file')}.`]
					.filter(Boolean)
					.join(' ') || 'Nothing changed.';
			notify(r.errors.length ? 'warn' : 'success', text);
			applied++;
			await cull.load();
		} catch (e) {
			if (e instanceof ApiError && e.status === 409) {
				notify('warn', 'Decisions changed while you were reviewing. Check the new numbers.');
			} else {
				confirming = false;
				notify('error', errorMessage(e));
			}
		} finally {
			busy = false;
			await refresh();
		}
	}
</script>

<Sheet.Root>
	<Sheet.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="outline">
				<HardDrive />Free up space
				{#if pending}<Badge>{pending}</Badge>{/if}
			</Button>
		{/snippet}
	</Sheet.Trigger>
	<Sheet.Content side="right" class="data-[side=right]:w-full sm:max-w-md">
		<Sheet.Header>
			<Sheet.Title>Free up space</Sheet.Title>
			<Sheet.Description>
				Culled files move to the trash first. They are deleted for good when the trash empties.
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
			<div>
				<Button disabled={nothing} onclick={() => (confirming = true)}>
					{#if !plan || nothing}
						Nothing to move
					{:else}
						Apply — {summary}
					{/if}
				</Button>
			</div>
			{#if errors.length}
				<Callout tone="warn" title="Some files couldn't be moved" ondismiss={() => (errors = [])}>
					{#each errors as err (err)}<div class="font-mono text-xs">{err}</div>{/each}
				</Callout>
			{/if}
			<TrashSummary refreshKey={applied} />
		</div>
	</Sheet.Content>
</Sheet.Root>

<ConfirmDialog bind:open={confirming} title="Apply your decisions?" confirmLabel="Move files" busyLabel="Moving…" destructive {busy} onconfirm={apply}>
	{#if plan}
		<ul class="grid list-disc gap-2 pl-5">
			{#if plan.trash_count}
				<li>
					<b class="text-foreground">{plural(plan.trash_count, 'file')}</b> ({bytes(plan.trash_bytes)}) move to the
					trash: RAWs of JPEG-only photos, JPEGs of RAW-only photos, and both files of rejects.
				</li>
			{/if}
			{#if plan.restore_count}
				<li><b class="text-foreground">{plan.restore_count}</b> come back out of the trash (you changed your mind).</li>
			{/if}
		</ul>
		<p>Nothing is deleted yet. Until the trash empties, undo by changing a decision and applying again.</p>
	{/if}
</ConfirmDialog>

<ConfirmDialog
	bind:open={forgetting}
	title="Forget the unfinished uploads?"
	confirmLabel="Forget them"
	destructive
	{busy}
	confirmDisabled={!forecast}
	onconfirm={forget}
>
	{#if forecastError}
		<p class="text-destructive">Couldn't check what's on the NAS: {forecastError}</p>
	{:else if forecast}
		{#if forecast.arrived}
			<p>{plural(forecast.arrived, 'upload')} already in the event's folder — kept, and marked uploaded.</p>
		{/if}
		{#if forecast.doomed.length}
			<p class="font-medium text-destructive">
				{plural(forecast.doomed.length, 'photo')} would be left with no file at all and go entirely:
				<span class="font-mono text-xs">{forecast.doomed.join(', ')}</span>
			</p>
		{/if}
		<p>
			A future run of the same card uploads the forgotten ones again like new files. Stop the import first
			if it's still running.
		</p>
	{:else}
		<p>Checking what's on the NAS…</p>
	{/if}
</ConfirmDialog>
