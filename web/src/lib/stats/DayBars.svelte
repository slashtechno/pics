<script lang="ts">
	import type { EventStats } from './api';

	/** One bar per day of the window, as tall as that day's visits. Days with nothing are empty slots. */
	let { days, window }: { days: EventStats['days']; window: number } = $props();

	const slots = $derived.by(() => {
		const byDay = new Map(days.map((d) => [d.day, d.visits]));
		return Array.from({ length: window }, (_, i) => {
			const d = new Date();
			d.setDate(d.getDate() - (window - 1 - i));
			const iso = d.toLocaleDateString('sv'); // yyyy-mm-dd, in the owner's day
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
