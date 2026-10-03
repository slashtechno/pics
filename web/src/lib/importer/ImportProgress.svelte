<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Progress from '$lib/ui/Progress.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';
	import type { Status } from './api';

	let { status, hubUrl }: { status: Status; hubUrl: string } = $props();
	const running = $derived(['scanning', 'analyzing', 'uploading'].includes(status.phase ?? ''));
	const cullUrl = $derived(`${hubUrl.replace(/\/$/, '')}/events/${status.event_id}`);
	const PHASES: Record<string, string> = {
		scanning: 'Reading the card and checking for duplicates…',
		analyzing: 'Finding faces, numbers, bursts and exposure…',
		uploading: 'Finishing uploads to the NAS…',
		done: 'Import finished',
		failed: 'Import stopped'
	};
</script>

<div class="progress">
	<h3>{#if running}<Spinner />{/if} {PHASES[status.phase ?? ''] ?? status.phase}</h3>
	{#if status.total}
		<Progress label="Analysed" value={(status.analyzed ?? 0) + (status.skipped ?? 0)} max={status.total} />
	{/if}
	{#if status.to_upload}
		<Progress label="Uploaded to the NAS" value={status.uploaded ?? 0} max={status.to_upload} />
	{/if}
	{#if status.skipped}<p class="muted">{status.skipped} already imported before, skipped.</p>{/if}

	{#if running}
		<Notice tone="warn">Don't eject the card or let this computer sleep until uploads finish.</Notice>
	{/if}
	{#if status.event_id && (status.phase === 'analyzing' || status.phase === 'uploading' || status.phase === 'done')}
		<div class="go">
			<Button variant="primary" href={cullUrl}>{status.phase === 'done' ? 'Start culling' : 'You can start culling now'} →</Button>
		</div>
	{/if}
	{#if status.errors?.length}
		<Notice tone="error">
			<b>{status.errors.length} problem{status.errors.length === 1 ? '' : 's'}</b>
			<ul>{#each status.errors as err, i (i)}<li>{err}</li>{/each}</ul>
			<p>Importing the same card again retries anything that didn't finish.</p>
		</Notice>
	{/if}
</div>

<style>
	.progress {
		display: grid;
		gap: var(--space-3);
	}
	h3 {
		display: flex;
		gap: var(--space-2);
		align-items: center;
	}
	p {
		margin: 0;
	}
	ul {
		margin: var(--space-1) 0;
		padding-left: 1.2em;
		font-family: var(--mono);
		font-size: var(--text-sm);
	}
</style>
