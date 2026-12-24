<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import Brand from '$lib/components/Brand.svelte';
	import Callout from '$lib/components/Callout.svelte';
	import FormField from '$lib/components/FormField.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import SettingSwitch from '$lib/components/SettingSwitch.svelte';
	import StatCard from '$lib/components/StatCard.svelte';
	import ThemeToggle from '$lib/components/ThemeToggle.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { bytes } from '$lib/format';
	import {
		hubEvents,
		info,
		isRunning,
		scan,
		sources,
		start,
		status as getStatus,
		stopImport,
		type HubEvent,
		type ScanOut,
		type Source,
		type Status
	} from './api';
	import EventPicker from './EventPicker.svelte';
	import ImportProgress from './ImportProgress.svelte';
	import { loadRecents, saveRecent } from './recents';
	import { forget, recall, remember } from '$lib/session';
	import { CHOICES_KEY, parseChoices } from './choices';
	import SourcePicker from './SourcePicker.svelte';
	import StepCard from './StepCard.svelte';

	let hubUrl = $state('');
	let detected = $state<Source[]>([]);
	let events = $state<HubEvent[]>([]);
	let recents = $state<string[]>(loadRecents());
	let scanned = $state<ScanOut | null>(null);
	let eventId = $state<number | null>(null);
	let subfolder = $state('');
	let mirror = $state(false);
	let reimport = $state(false);
	let status = $state<Status | null>(null);
	let error = $state('');
	let ready = $state(false);
	let busy = $state<'scanning' | 'starting' | null>(null); // one request at a time, so a slow scan can't land after a newer one
	let missedPolls = $state(0);
	const lost = $derived(missedPolls >= 3);

	const running = $derived(isRunning(status));

	$effect(() => {
		const reachable = info();
		reachable.catch(() => {
			error = 'The import page runs on the computer with the photos: start it there with `pics importer`.';
		});
		Promise.all([reachable, sources(), hubEvents(), getStatus()])
			.then(([i, s, e, st]) => {
				hubUrl = i.hub_url;
				detected = s;
				events = e;
				if (st.phase && st.phase !== 'idle') {
					status = st;
					choicesRestored = true; // an import's own status is the memory; choices are for the next one
				} else void restoreChoices();
				ready = true;
			})
			.catch((e) => (error ||= errorMessage(e)));
	});

	// Poll for newly detected cards while choosing, and for progress while importing. An import that has finished
	// (or the page before it is ready) can't act on the answer, so don't keep the timer then.
	$effect(() => {
		if (!ready || (status && !running)) return;
		if (!status && scanned) return;
		let waiting = false; // a slow answer must not pile up behind the next tick
		const t = setInterval(async () => {
			if (waiting) return;
			waiting = true;
			try {
				if (status) {
					const next = await getStatus().catch(() => null);
					missedPolls = next ? 0 : missedPolls + 1;
					if (!next || !status) return; // `status` is null again if the page was reset meanwhile
					if (next.phase === 'idle') {
						reset();
						error = 'The importer was restarted, so the import stopped. Import the same folder again to resume it.';
					} else status = next;
				} else detected = await sources().catch(() => detected);
			} finally {
				waiting = false;
			}
		}, 1000);
		return () => clearInterval(t);
	});

	// A reload keeps what you chose before pressing Start; once an import runs, the server's status is the memory.
	let choicesRestored = $state(false); // saving waits for this, or the empty form would overwrite what was remembered
	async function restoreChoices() {
		try {
			const saved = recall(CHOICES_KEY, parseChoices);
			if (!saved) return;
			busy = 'scanning';
			scanned = await scan(saved.path); // silently: a card that is gone is not an error on a page that just opened
			if (events.some((e) => e.id === saved.eventId && e.folder === saved.eventFolder)) eventId = saved.eventId;
			subfolder = saved.subfolder;
			mirror = saved.mirror;
			reimport = saved.reimport;
		} catch {
			// the folder is gone: start from the top
		} finally {
			busy = null;
			choicesRestored = true;
		}
	}
	$effect(() => {
		if (!choicesRestored || status) return;
		if (scanned) remember(CHOICES_KEY, { path: scanned.path, eventId, eventFolder: events.find((e) => e.id === eventId)?.folder ?? null, subfolder, mirror, reimport });
		else forget(CHOICES_KEY);
	});

	async function pick(path: string) {
		error = '';
		busy = 'scanning';
		try {
			scanned = await scan(path);
			recents = saveRecent(recents, path);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = null;
		}
	}

	async function go() {
		if (!scanned || eventId === null || busy) return;
		error = '';
		busy = 'starting';
		try {
			status = await start(scanned.path, eventId, subfolder, mirror, reimport);
			forget(CHOICES_KEY); // from here the importer's own status is the memory
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = null;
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
		reimport = false;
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
			{#if lost}
				<Callout tone="error" title="The importer isn't answering">
					If it was closed, start it again with <code>pics importer</code> and import the same folder to resume.
				</Callout>
			{:else}
				<ImportProgress {status} {hubUrl} onstop={stop} />
			{/if}
			{#if !running}<div><Button variant="outline" onclick={reset}>Import another folder</Button></div>{/if}
		</StepCard>
	{:else if ready}
		<StepCard step={1} title="Choose a folder or card">
			<SourcePicker sources={detected} {recents} busy={busy !== null} onpick={pick} />
			{#if busy === 'scanning'}
				<p class="text-sm text-muted-foreground" role="status">Reading the folder…</p>
			{:else if scanned}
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
				<form class="grid gap-4" onsubmit={(e) => (e.preventDefault(), go())}>
				<p class="text-sm text-muted-foreground">
					Photos are analysed here, then uploaded to the NAS. Ones already imported (in any event) are skipped.
					Nothing in the source folder is changed.
				</p>
				<FormField label="Inside a sub-folder (optional)">
					<Input placeholder="empty — straight into the event’s folder" bind:value={subfolder} />
				</FormField>
				<SettingSwitch
					bind:checked={mirror}
					label="Keep the source folder names (optional)"
					hint="e.g. 100NIKON, inside the sub-folder above"
				/>
				<SettingSwitch
					bind:checked={reimport}
					label="Also import files I deleted before (optional)"
					hint="Files you emptied from the trash are skipped otherwise, so a card you re-import doesn’t bring back the rejects"
				/>
				<div><Button type="submit" size="lg" disabled={eventId === null || busy !== null}>Start import</Button></div>
				</form>
			</StepCard>
		{/if}
	{/if}
</PageShell>
