<script lang="ts">
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import Callout from '$lib/components/Callout.svelte';
	import ProgressRow from '$lib/components/ProgressRow.svelte';
	import { Button } from '$lib/components/ui/button';
	import { plural } from '$lib/format';
	import { isRunning, type Status } from './api';

	let { status, hubUrl, onstop }: { status: Status; hubUrl: string; onstop?: () => void } = $props();
	const running = $derived(isRunning(status));
	let confirmingStop = $state(false);
	const cullUrl = $derived(`${hubUrl.replace(/\/$/, '')}/events/${status.event_id}`);
	const PHASES: Record<string, string> = {
		scanning: 'Reading the folder and checking for duplicates…',
		analyzing: 'Finding faces, numbers, bursts and exposure…',
		uploading: 'Finishing uploads to the NAS…',
		done: 'Import finished',
		failed: 'Import stopped',
		stopped: 'Import stopped early'
	};
</script>

<div class="grid gap-4">
	<h3 class="flex items-center gap-2 font-medium">
		{#if running}<LoaderCircle class="size-4 animate-spin" />{/if}
		{PHASES[status.phase ?? ''] ?? status.phase}
	</h3>
	{#if status.total}
		<ProgressRow label="Analysed" value={(status.analyzed ?? 0) + (status.skipped ?? 0) + (status.failed ?? 0)} max={status.total} />
	{/if}
	{#if status.to_upload}
		<ProgressRow label="Uploaded to the NAS" value={status.uploaded ?? 0} max={status.to_upload} />
	{/if}
	{#if status.skipped}<p class="text-sm text-muted-foreground">{status.skipped} already imported before, skipped.</p>{/if}
	{#if status.failed}<p class="text-sm text-muted-foreground">{plural(status.failed, 'photo')} not imported; the reasons are listed below.</p>{/if}
	{#if status.previously_deleted}
		<p class="text-sm text-muted-foreground">
			{status.previously_deleted} of those were deleted from the trash earlier. To bring them back, import again with “Also import files I deleted before” on.
		</p>
	{/if}
	{#if status.decisions_reset}
		<p class="text-sm text-muted-foreground">
			{status.decisions_reset} photos came back with a file you had decided to drop, so they are undecided again.
		</p>
	{/if}

	{#if status.phase === 'stopped'}
		<Callout tone="warn">
			Stopped early. Uploaded photos are imported as usual; the rest stays pending on the hub. Import the same
			folder again to resume it, or open Apply decisions on the event's page and choose “Forget the unfinished uploads”.
		</Callout>
	{/if}
	{#if running && onstop}
		<div><Button variant="outline" onclick={() => (confirmingStop = true)}>Stop the import</Button></div>
	{/if}
	{#if running}
		<Callout tone="warn">Don't eject the card or drive, or let this computer sleep until uploads finish.</Callout>
	{/if}
	{#if status.event_id && (status.phase === 'analyzing' || status.phase === 'uploading' || status.phase === 'done')}
		<div>
			<Button href={cullUrl} size="lg">
				{status.phase === 'done' ? 'Start culling' : 'You can start culling now'}<ArrowRight />
			</Button>
		</div>
	{/if}
	{#if status.errors?.length}
		<Callout tone="error" title={plural(status.errors.length, 'problem')}>
			<ul class="my-1 list-disc pl-5 font-mono text-xs">{#each status.errors as err, i (i)}<li>{err}</li>{/each}</ul>
			<p>Importing the same folder again retries anything that didn't finish.</p>
		</Callout>
	{/if}
</div>

<ConfirmDialog
	bind:open={confirmingStop}
	title="Stop the import?"
	confirmLabel="Stop"
	destructive
	onconfirm={() => ((confirmingStop = false), onstop?.())}
>
	<p>Photos already uploaded stay imported. A later run of this folder picks up the rest.</p>
</ConfirmDialog>
