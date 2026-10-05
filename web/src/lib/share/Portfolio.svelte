<script lang="ts">
	import { day } from '$lib/format';
	import { discoverable, photoUrl, profile, type DiscoverableEvent, type ProfileOut } from './api';

	// The public home page: the owner's discoverable events, covers first. Minimal on purpose.
	let events = $state<DiscoverableEvent[] | null>(null);
	let error = $state(false);
	let who = $state<ProfileOut | null>(null);

	$effect(() => {
		discoverable().then((e) => (events = e), () => (error = true));
		// The footer links are optional: without the profile the footer is just absent.
		profile().then((a) => (who = a), () => {});
	});
</script>

<div class="mx-auto max-w-5xl px-4 py-12">
	{#if events?.length}
		<div class="columns-1 gap-4 sm:columns-2 lg:columns-3">
			{#each events as e (e.address)}
				<a
					href="/e/{e.address}"
					class="group mb-4 block break-inside-avoid overflow-hidden rounded-xl bg-stage ring-1 ring-transparent transition hover:opacity-95"
				>
					{#if e.cover}
						<img
							src={photoUrl(e.address, e.cover, 'thumb')}
							alt={e.name}
							class="block w-full transition group-hover:scale-101"
						/>
					{/if}
					<div class="flex items-baseline justify-between gap-2 px-3 py-2.5">
						<span class="truncate text-sm font-medium">{e.name}</span>
						<span class="shrink-0 text-xs text-muted-foreground">{day(e.date)}</span>
					</div>
				</a>
			{/each}
		</div>
	{:else if events}
		<p class="text-sm text-muted-foreground">Nothing public yet.</p>
	{:else if error}
		<p class="text-sm text-muted-foreground">Nothing here right now.</p>
	{/if}
</div>

{#if who?.website || who?.instagram}
	<footer class="flex items-center justify-center gap-5 border-t border-border/50 px-4 pb-10 pt-8 text-sm text-muted-foreground">
		{#if who?.website}
			<a href={who.website.url} rel="noopener" class="hover:text-foreground hover:underline">{who.website.display}</a>
		{/if}
		{#if who?.instagram}
			<a href={who.instagram.url} rel="noopener" class="hover:text-foreground hover:underline">{who.instagram.display}</a>
		{/if}
	</footer>
{/if}
