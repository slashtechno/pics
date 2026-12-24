<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import { page } from '$app/state';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import StatCard from '$lib/components/StatCard.svelte';
	import { Button } from '$lib/components/ui/button';
	import { thumbUrl } from '$lib/cull/api';
	import { getEvent, type EventOut } from '$lib/events/api';
	import { eventStats, type EventStats } from '$lib/stats/api';
	import DayBars from '$lib/stats/DayBars.svelte';
	import LabelList from '$lib/stats/LabelList.svelte';
	import { plural } from '$lib/format';

	const id = Number(page.params.id);
	const WINDOWS = [7, 30, 90];
	let window = $state(30);
	let event = $state<EventOut | null>(null);
	let stats = $state<EventStats | null>(null);
	let error = $state('');

	$effect(() => {
		getEvent(id).then((e) => (event = e), (e) => (error = errorMessage(e)));
	});
	$effect(() => {
		stats = null;
		eventStats(id, window).then((s) => (stats = s), (e) => (error = errorMessage(e)));
	});
</script>

<PageShell>
	<PageHeader
		title="Activity{event ? ` · ${event.name}` : ''}"
		description="Anonymous counts from the share link, yours included: no addresses, cookies or devices are stored, only totals per day."
	>
		{#snippet actions()}
			<div class="flex gap-1">
				{#each WINDOWS as w (w)}
					<Button size="sm" variant={window === w ? 'secondary' : 'ghost'} onclick={() => (window = w)}>{w} days</Button>
				{/each}
			</div>
			<Button variant="outline" size="sm" href="/events/{id}"><ArrowLeft />Photos</Button>
		{/snippet}
	</PageHeader>
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	{#if stats}
		<div class="grid grid-cols-2 gap-4 sm:grid-cols-4">
			<StatCard label="Visits" value={stats.totals.visits} />
			<StatCard label="Searches" value={stats.totals.searches} />
			<StatCard label="Photos viewed" value={stats.totals.views} />
			<StatCard label="Downloads" value={stats.totals.downloads} />
		</div>
		<DayBars days={stats.days} lastDay={stats.last_day} {window} />
		<div class="grid gap-6 sm:grid-cols-3">
			<LabelList title="Countries" rows={stats.countries} />
			<LabelList title="Systems" rows={stats.systems} />
			<LabelList title="Browsers" rows={stats.browsers} />
		</div>
		<section class="grid gap-2">
			<h2 class="text-sm font-medium">Most popular photos</h2>
			{#if stats.top_photos.length}
				<ul class="grid grid-cols-2 gap-3 sm:grid-cols-5">
					{#each stats.top_photos as p (p.photo_id)}
						<li class="grid gap-1 text-xs text-muted-foreground">
							<img src={thumbUrl(p.photo_id)} alt="" loading="lazy" class="aspect-[3/2] w-full rounded-md object-cover ring-1 ring-border" />
							{plural(p.views, 'view')} · {plural(p.downloads, 'download')}
						</li>
					{/each}
				</ul>
			{:else}
				<p class="text-sm text-muted-foreground">No photo has been opened yet.</p>
			{/if}
		</section>
	{:else if !error}
		<LoadingList rows={4} class="h-16" />
	{/if}
</PageShell>
