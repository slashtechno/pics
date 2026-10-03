<script lang="ts">
	import { ApiError, errorMessage } from '$lib/api/client';
	import { day } from '$lib/format';
	import Card from '$lib/ui/Card.svelte';
	import EmptyState from '$lib/ui/EmptyState.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import Spinner from '$lib/ui/Spinner.svelte';
	import { eventInfo, gallery, searchNumber, searchSelfie, type EventInfo, type SharePhoto } from './api';
	import NumberSearch from './NumberSearch.svelte';
	import PhotoViewer from './PhotoViewer.svelte';
	import ResultsGrid from './ResultsGrid.svelte';
	import SelfieSearch from './SelfieSearch.svelte';

	let { token }: { token: string } = $props();

	let info = $state<EventInfo | null>(null);
	let broken = $state('');
	let results = $state<SharePhoto[] | null>(null);
	let searching = $state(false);
	let error = $state('');
	let open = $state<SharePhoto | null>(null);
	let all = $state<SharePhoto[] | null>(null);
	let lastSearch = $state<'selfie' | 'number'>('selfie');

	$effect(() => {
		eventInfo(token).then(
			(i) => {
				info = i;
				if (i.gallery) gallery(token).then((g) => (all = g.photos), () => (all = []));
			},
			(e) => (broken = errorMessage(e))
		);
	});

	async function search(kind: 'selfie' | 'number', run: () => Promise<{ photos: SharePhoto[] }>) {
		lastSearch = kind;
		searching = true;
		error = '';
		results = null;
		try {
			results = (await run()).photos;
		} catch (e) {
			error = e instanceof ApiError && e.status === 0 ? 'No connection. Try again.' : errorMessage(e);
		} finally {
			searching = false;
		}
	}
</script>

<main class="share">
	{#if broken}
		<EmptyState title="This link doesn't work">{broken}</EmptyState>
	{:else if !info}
		<Spinner />
	{:else}
		<header>
			<h1>{info.name}</h1>
			<p class="muted">{day(info.date)} · {info.photo_count} photos</p>
		</header>
		<Card>
			<h2>Find photos of you</h2>
			<SelfieSearch busy={searching} onsearch={(f) => search('selfie', () => searchSelfie(token, f))} />
			{#if info.has_numbers}
				<div class="or"><span>or</span></div>
				<NumberSearch busy={searching} onsearch={(n) => search('number', () => searchNumber(token, n))} />
			{/if}
		</Card>
		{#if searching}<p class="center"><Spinner /> Looking…</p>{/if}
		{#if error}<Notice tone="error">{error}</Notice>{/if}
		{#if results}
			{#if results.length}
				<p>Found {results.length}. Tap one to view and download.</p>
				<ResultsGrid {token} photos={results} onopen={(p) => (open = p)} />
			{:else}
				<EmptyState title="No photos found">
					{lastSearch === 'selfie'
						? 'Try another selfie in good light, facing the camera.'
						: 'No shared photos with that number yet. Numbers are read automatically and can be missed; try a selfie too.'}
				</EmptyState>
			{/if}
		{/if}
		{#if info.gallery && all?.length}
			<section class="gallery">
				<h2>Browse all photos</h2>
				<ResultsGrid {token} photos={all} onopen={(p) => (open = p)} />
			</section>
		{/if}
	{/if}
</main>

<PhotoViewer {token} bind:photo={open} />

<style>
	.share {
		max-width: 640px;
		margin: 0 auto;
		padding: var(--space-5) var(--space-4);
		display: grid;
		gap: var(--space-4);
	}
	header {
		text-align: center;
	}
	h1 {
		font-size: 1.75rem;
	}
	h2 {
		font-size: var(--text-lg);
		text-align: center;
	}
	header p {
		margin: var(--space-1) 0 0;
	}
	.or {
		display: flex;
		align-items: center;
		gap: var(--space-3);
		color: var(--muted);
		font-size: var(--text-sm);
	}
	.or::before,
	.or::after {
		content: '';
		flex: 1;
		border-top: 1px solid var(--border);
	}
	.center {
		text-align: center;
	}
	.gallery {
		display: grid;
		gap: var(--space-3);
		margin-top: var(--space-4);
	}
</style>
