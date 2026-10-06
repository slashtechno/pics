<script lang="ts">
	import { day } from '$lib/format';
	import { discoverable, photoUrl, type DiscoverableEvent } from './api';
	import ProfileFooter from './ProfileFooter.svelte';

	// The public home page: the owner's discoverable events, covers first. Minimal on purpose.
	let events = $state<DiscoverableEvent[] | null>(null);
	let error = $state(false);

	$effect(() => {
		discoverable().then((e) => (events = e), () => (error = true));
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

<ProfileFooter />
