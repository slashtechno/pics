<script lang="ts">
	import { day } from '$lib/format';
	import { discoverable, type DiscoverableEvent } from './api';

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
			{#each events as e (e.slug)}
				<a
					href="/e/{e.slug}"
					class="group mb-4 block break-inside-avoid overflow-hidden rounded-xl bg-stage ring-1 ring-transparent transition hover:opacity-95"
				>
					{#if e.cover}
						<img
							src="/api/share/{e.slug}/photos/{e.cover}/thumb"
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
	<p class="mt-12 text-center text-[11px] text-muted-foreground/70">
		<a href="/login" class="hover:underline">Log in</a>
	</p>
</div>