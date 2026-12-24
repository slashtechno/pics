<script lang="ts">
	import type { EventStats } from './api';

	/** One bar per day of the window, as tall as that day's visits. Days with nothing are empty slots. */
	let { days, lastDay, window }: { days: EventStats['days']; lastDay: string; window: number } = $props();

	const slots = $derived.by(() => {
		const byDay = new Map(days.map((d) => [d.day, d.visits]));
		return Array.from({ length: window }, (_, i) => {
			// Back from the server's last day: it counts by its own date, which need not be the browser's.
			const iso = new Date(Date.parse(lastDay) - (window - 1 - i) * 86_400_000).toISOString().slice(0, 10);
			return { iso, visits: byDay.get(iso) ?? 0 };
		});
	});
	const peak = $derived(Math.max(1, ...slots.map((s) => s.visits)));
</script>

<div class="flex h-24 items-end gap-px" role="img" aria-label="Visits per day">
	{#each slots as s (s.iso)}
		<div
			class="min-w-0 flex-1 rounded-t-sm bg-primary/70"
			style:height="{Math.max(s.visits ? 4 : 1, (s.visits / peak) * 100)}%"
			title="{s.iso}: {s.visits} visits"
		></div>
	{/each}
</div>
