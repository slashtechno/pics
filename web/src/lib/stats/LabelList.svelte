<script lang="ts">
	import type { EventStats } from './api';

	let { title, rows }: { title: string; rows: EventStats['countries'] } = $props();
	const total = $derived(rows.reduce((n, r) => n + r.count, 0));
</script>

<section class="grid content-start gap-2">
	<h2 class="text-sm font-medium">{title}</h2>
	{#each rows as r (r.label)}
		<div class="grid gap-0.5 text-sm">
			<div class="flex justify-between gap-2">
				<span class="truncate">{r.label}</span>
				<span class="text-muted-foreground tabular-nums">{r.count}</span>
			</div>
			<div class="h-1 rounded-full bg-muted"><div class="h-full rounded-full bg-primary/70" style:width="{(r.count / total) * 100}%"></div></div>
		</div>
	{:else}
		<p class="text-sm text-muted-foreground">Nothing yet.</p>
	{/each}
</section>
