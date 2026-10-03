<script lang="ts">
	import { APP_NAME } from '$lib/app';
	import { errorMessage } from '$lib/api/client';
	import { bytes } from '$lib/format';
	import Button from '$lib/ui/Button.svelte';
	import Card from '$lib/ui/Card.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';
	import { hubEvents, info, scan, sources, start, status as getStatus, type HubEvent, type ScanOut, type Source, type Status } from './api';
	import EventPicker from './EventPicker.svelte';
	import ImportProgress from './ImportProgress.svelte';
	import SourcePicker from './SourcePicker.svelte';

	let hubUrl = $state('');
	let cards = $state<Source[]>([]);
	let events = $state<HubEvent[]>([]);
	let scanned = $state<ScanOut | null>(null);
	let eventId = $state<number | null>(null);
	let status = $state<Status | null>(null);
	let error = $state('');
	let ready = $state(false);

	const running = $derived(['scanning', 'analyzing', 'uploading'].includes(status?.phase ?? ''));

	$effect(() => {
		info().catch(() => {
			error = 'The import page runs on the computer with the memory card: start it there with `proofs importer`.';
		});
		Promise.all([info(), sources(), hubEvents(), getStatus()])
			.then(([i, s, e, st]) => {
				hubUrl = i.hub_url;
				cards = s;
				events = e;
				if (st.phase && st.phase !== 'idle') status = st;
				ready = true;
			})
			.catch((e) => (error ||= `Can't reach the hub: ${errorMessage(e)}`));
	});

	// Poll for new cards while choosing, and for progress while importing
	$effect(() => {
		const t = setInterval(async () => {
			if (status) status = await getStatus().catch(() => status);
			else if (!scanned) cards = await sources().catch(() => cards);
		}, 1000);
		return () => clearInterval(t);
	});

	async function pick(path: string) {
		error = '';
		try {
			scanned = await scan(path);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function go() {
		if (!scanned || eventId === null) return;
		error = '';
		try {
			status = await start(scanned.path, eventId);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	function reset() {
		status = null;
		scanned = null;
		eventId = null;
		hubEvents().then((e) => (events = e));
	}
</script>

<main class="page">
	<h1>{APP_NAME} · Import</h1>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	{#if !ready && !error}
		<Spinner />
	{:else if status}
		<Card title={running ? "Importing" : "Import"}>
			<ImportProgress {status} {hubUrl} />
			{#if !running}<div><Button onclick={reset}>Import another card</Button></div>{/if}
		</Card>
	{:else if ready}
		<Card title="1. Choose a memory card">
			<SourcePicker sources={cards} onpick={pick} />
			{#if scanned}
				<Notice tone="info">
					<b>{scanned.path}</b>: {scanned.jpegs} JPEG + {scanned.raws} RAW, {bytes(scanned.bytes)}
				</Notice>
			{/if}
		</Card>
		{#if scanned}
			<Card title="2. Choose the event">
				<EventPicker {events} bind:selected={eventId} oncreated={(e) => ((events = [e, ...events]), (eventId = e.id))} />
			</Card>
			<Card title="3. Import">
				<p class="muted">
					Photos are analysed here, then uploaded to the NAS. Ones already imported (in any event) are skipped.
					Nothing on the card is changed.
				</p>
				<div><Button variant="primary" size="lg" disabled={eventId === null} onclick={go}>Start import</Button></div>
			</Card>
		{/if}
	{/if}
</main>

<style>
	p {
		margin: 0;
	}
</style>
