<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import LinkIcon from '@lucide/svelte/icons/link-2-off';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import Search from '@lucide/svelte/icons/search';
	import SearchX from '@lucide/svelte/icons/search-x';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { ApiError, errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import EmptyState from '$lib/components/EmptyState.svelte';
	import LoadingGrid from '$lib/components/LoadingGrid.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import OrDivider from '$lib/components/OrDivider.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { day, plural } from '$lib/format';
	import { rise } from '$lib/motion';
	import { notify } from '$lib/toast';
	import { cn } from '$lib/utils';
	import { eventInfo, gallery, searchNumber, searchSelfie, type EventInfo, type SharePhoto } from './api';
	import NumberSearch from './NumberSearch.svelte';
	import PhotoViewer from './PhotoViewer.svelte';
	import ProfileFooter from './ProfileFooter.svelte';
	import ResultsGrid from './ResultsGrid.svelte';
	import SelfieSearch from './SelfieSearch.svelte';

	let { address }: { address: string } = $props();

	let info = $state<EventInfo | null>(null);
	let broken = $state(''); // the hub says there is no such link
	let failed = $state(''); // the page couldn't load, which says nothing about the link
	let results = $state<SharePhoto[] | null>(null);
	let searching = $state(false);
	let error = $state('');
	let open = $state<SharePhoto | null>(null);
	let openFrom = $state<SharePhoto[]>([]); // the list the open photo came from; the viewer's ‹ › walk it

	function view(list: SharePhoto[], photo: SharePhoto) {
		openFrom = list;
		open = photo;
	}
	let all = $state<SharePhoto[] | null>(null);
	let galleryError = $state('');
	let searchOpen = $state(false);
	let lastSearch = $state<'selfie' | 'number'>('selfie');

	function load() {
		failed = '';
		eventInfo(address).then(
			(i) => {
				info = i;
				if (i.gallery) loadGallery();
			},
			(e) => {
				if (e instanceof ApiError && e.status === 404) broken = e.detail;
				else failed = errorMessage(e);
			}
		);
	}
	$effect(load);

	function loadGallery() {
		galleryError = '';
		gallery(address).then(showGallery, (e) => (galleryError = errorMessage(e)));
	}

	/** A link to one photo (`?photo=78`) opens it from the gallery list, so it only works where there is a gallery. */
	function showGallery(g: { photos: SharePhoto[] }) {
		all = g.photos;
		const param = page.url.searchParams.get('photo');
		if (param === null) return;
		const found = g.photos.find((p) => p.id === Number(param));
		// The viewer puts ?photo= back when it opens: start from the plain address so Back lands there, not on a link that reopens it.
		replaceState(page.url.pathname, {});
		// One message for every miss (removed, never shared, or made up): it must not say which.
		if (found) view(g.photos, found);
		else notify('info', "That photo isn't available");
	}

	async function search(kind: 'selfie' | 'number', run: () => Promise<{ photos: SharePhoto[] }>) {
		lastSearch = kind;
		searching = true;
		error = '';
		results = null;
		try {
			results = (await run()).photos;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			searching = false;
		}
	}
</script>

<PageShell size="default" class="gap-8">
	{#if broken}
		<div class="mx-auto w-full max-w-md">
			<EmptyState title="This link doesn't work" icon={LinkIcon}>{broken}</EmptyState>
		</div>
	{:else if failed}
		<div class="mx-auto w-full max-w-md">
			<EmptyState title="Couldn't load this page" icon={RefreshCw}>
				{failed}
				{#snippet action()}<Button variant="outline" onclick={load}>Try again</Button>{/snippet}
			</EmptyState>
		</div>
	{:else if !info}
		<LoadingList rows={2} class="mx-auto h-40 w-full max-w-md" />
	{:else}
		<header class="grid gap-1 text-center">
			<h1 class="text-3xl font-semibold tracking-tight">{info.name}</h1>
			<p class="text-sm text-muted-foreground">{day(info.date)} · {plural(info.photo_count, 'photo')}</p>
			{#if info.notice}
				<!-- The owner's line, rendered and sanitized server-side (hub/share/notice.py) — the only
				     thing this page ever puts in as HTML, and never anything the server didn't whitelist. -->
				<div
					class="mt-1 text-sm text-pretty text-muted-foreground [&_a]:underline [&_a]:underline-offset-2 [&_p+p]:mt-2"
				>{@html info.notice}</div>
			{/if}
		</header>
		{#if info.gallery}
			<button
				type="button"
				class="mx-auto flex w-full max-w-md items-center justify-center gap-2 rounded-lg border py-2 text-sm text-muted-foreground hover:text-foreground focus-ring"
				aria-expanded={searchOpen}
				onclick={() => (searchOpen = !searchOpen)}
			>
				<Search class="size-4" />Find photos of you
				<ChevronDown class={cn('size-4 transition', searchOpen && 'rotate-180')} />
			</button>
		{/if}
		{#if searchOpen || !info.gallery}
			<Card.Root class="mx-auto w-full max-w-md">
				{#if !info.gallery}<Card.Header><Card.Title class="text-center text-base">Find photos of you</Card.Title></Card.Header>{/if}
				<Card.Content class="grid gap-4">
					<SelfieSearch busy={searching} onsearch={(f) => search('selfie', () => searchSelfie(address, f))} />
					{#if info.has_numbers}
						<OrDivider />
						<NumberSearch busy={searching} onsearch={(n) => search('number', () => searchNumber(address, n))} />
					{/if}
				</Card.Content>
			</Card.Root>
		{/if}
		{#if searching}
			<div class="grid gap-3" in:rise>
				<p class="text-center text-sm text-muted-foreground" role="status">Looking…</p>
				<LoadingGrid />
			</div>
		{/if}
		{#if error}<div class="mx-auto w-full max-w-md"><Callout tone="error">{error}</Callout></div>{/if}
		{#if results}
			<section class="grid gap-3" in:rise>
				{#if results.length}
					<p class="text-center text-sm" role="status">Found {results.length}. Tap one to view and download.</p>
					<ResultsGrid {address} photos={results} onopen={(p) => view(results!, p)} />
				{:else}
					<div class="mx-auto w-full max-w-md">
						<EmptyState title="No photos found" icon={SearchX}>
							{lastSearch === 'selfie'
								? 'Try another selfie in good light, facing the camera.'
								: 'No shared photos with that number yet. Numbers are read automatically and can be missed; try a selfie too.'}
						</EmptyState>
					</div>
				{/if}
			</section>
		{/if}
		{#if galleryError}
			<div class="mx-auto w-full max-w-md">
				<Callout tone="error" title="Couldn't load the gallery">
					<p>{galleryError}</p>
					<Button variant="outline" size="sm" class="mt-2" onclick={loadGallery}>Try again</Button>
				</Callout>
			</div>
		{/if}
		{#if info.gallery && all?.length}
			<section class="grid gap-3">
				<h2 class="text-lg font-semibold">Browse all photos</h2>
				<ResultsGrid {address} photos={all} onopen={(p) => view(all!, p)} />
			</section>
		{/if}
	{/if}
</PageShell>
<ProfileFooter />

<PhotoViewer {address} bind:photo={open} photos={openFrom} linkable={info?.gallery ?? false} />
