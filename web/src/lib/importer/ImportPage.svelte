<script lang="ts">
		import { errorMessage } from '$lib/api/client';
	import { bytes } from '$lib/format';
	import Brand from '$lib/components/Brand.svelte';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import StatCard from '$lib/components/StatCard.svelte';
	import ThemeToggle from '$lib/components/ThemeToggle.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { Label } from '$lib/components/ui/label';
	import { Switch } from '$lib/components/ui/switch';
	import FormField from '$lib/components/FormField.svelte';
	import { hubEvents, info, scan, sources, start, status as getStatus, stopImport, type HubEvent, type ScanOut, type Source, type Status } from './api';
	import EventPicker from './EventPicker.svelte';
	import ImportProgress from './ImportProgress.svelte';
	import SourcePicker from './SourcePicker.svelte';
	import StepCard from './StepCard.svelte';

	let hubUrl = $state('');
	let cards = $state<Source[]>([]);
	let events = $state<HubEvent[]>([]);
	let recents = $state<string[]>(JSON.parse(localStorage.getItem('pics.recent-folders') ?? '[]') as string[]);
	let scanned = $state<ScanOut | null>(null);
	let eventId = $state<number | null>(null);
	let subfolder = $state('');
	let mirror = $state(false);
	let status = $state<Status | null>(null);
	let error = $state('');
	let ready = $state(false);

	const running = $derived(['scanning', 'analyzing', 'uploading'].includes(status?.phase ?? ''));

	$effect(() => {
		info().catch(() => {
			error = 'The import page runs on the computer with the memory card: start it there with `pics importer`.';
		});
		Promise.all([info(), sources(), hubEvents(), getStatus()])
			.then(([i, s, e, st]) => {
				hubUrl = i.hub_url;
				cards = s;
				events = e;
				if (st.phase && st.phase !== 'idle') status = st;
				ready = true;
			})
			.catch((e) => (error ||= errorMessage(e)));
	});

	// Poll for new cards while choosing, and for progress while importing. An import that has finished
	// (or the page before it is ready) can't act on the answer, so don't keep the timer then.
	$effect(() => {
		if (!ready || (status && !running)) return;
		if (!status && scanned) return;
		const t = setInterval(async () => {
			if (status) status = await getStatus().catch(() => status);
			else cards = await sources().catch(() => cards);
		}, 1000);
		return () => clearInterval(t);
	});

	async function pick(path: string) {
		error = '';
		try {
			scanned = await scan(path);
			recents = [path, ...recents.filter((r) => r !== path)].slice(0, 5);
			localStorage.setItem('pics.recent-folders', JSON.stringify(recents));
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function go() {
		if (!scanned || eventId === null) return;
		error = '';
		try {
			status = await start(scanned.path, eventId, subfolder, mirror);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function stop() {
		try {
			status = await stopImport();
		} catch (e) {
			error = errorMessage(e);
		}
	}

	function reset() {
		status = null;
		scanned = null;
		eventId = null;
		subfolder = '';
		mirror = false;
		hubEvents().then((e) => (events = e));
	}
</script>

<PageShell size="form">
	<header class="flex items-center justify-between">
		<h1 class="flex items-baseline gap-2 text-2xl"><Brand class="text-2xl" /><span class="text-muted-foreground">Import</span></h1>
		<ThemeToggle />
	</header>
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	{#if !ready && !error}
		<LoadingList rows={2} class="h-32" />
	{:else if status}
		<StepCard title={running ? 'Importing' : 'Import'}>
			<ImportProgress {status} {hubUrl} onstop={stop} />
			{#if !running}<div><Button variant="outline" onclick={reset}>Import another card</Button></div>{/if}
		</StepCard>
	{:else if ready}
		<StepCard step={1} title="Choose a memory card">
			<SourcePicker sources={cards} {recents} onpick={pick} />
			{#if scanned}
				<Callout tone="info">
					<b class="break-all">{scanned.path}</b>
					<div class="mt-2 flex gap-6">
						<StatCard label="JPEG" value={scanned.jpegs} />
						<StatCard label="RAW" value={scanned.raws} />
						<StatCard label="total" value={bytes(scanned.bytes)} />
					</div>
				</Callout>
			{/if}
		</StepCard>
		{#if scanned}
			<StepCard step={2} title="Choose the event">
				<EventPicker {events} bind:selected={eventId} oncreated={(e) => ((events = [e, ...events]), (eventId = e.id))} />
			</StepCard>
			<StepCard step={3} title="Import">
				<p class="text-sm text-muted-foreground">
					Photos are analysed here, then uploaded to the NAS. Ones already imported (in any event) are skipped.
					Nothing on the card is changed.
				</p>
				<FormField label="Inside a sub-folder (optional)">
					<Input placeholder="empty — straight into the event’s folder" bind:value={subfolder} />
				</FormField>
				<FormField label="Keep the card’s folder names (optional)">
					<div class="flex items-center gap-2">
						<Switch id="mirror" bind:checked={mirror} />
						<Label for="mirror" class="font-normal">e.g. 100NIKON, inside the sub-folder above</Label>
					</div>
				</FormField>
				<div><Button size="lg" disabled={eventId === null} onclick={go}>Start import</Button></div>
			</StepCard>
		{/if}
	{/if}
</PageShell>
