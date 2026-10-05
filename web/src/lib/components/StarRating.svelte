<script lang="ts">
	import Star from '@lucide/svelte/icons/star';
	import { cn } from '$lib/utils';

	// Read-only when `onchange` is missing. As a picker, clicking the current rating again clears it —
	// said out loud in the title, because a control that looks inert is a control nobody clears with.
	let {
		value,
		onchange,
		size = 'sm'
	}: { value: number; onchange?: (value: number) => void; size?: 'sm' | 'lg' } = $props();
	const icon = $derived(size === 'lg' ? 'size-6' : 'size-3');
</script>

{#if onchange}
	<div class="inline-flex" role="group" aria-label="Minimum stars">
		{#each [1, 2, 3, 4, 5] as n (n)}
			<button
				type="button"
				class="rounded p-1 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
				aria-label="{n} star{n === 1 ? '' : 's'}"
				aria-pressed={value >= n}
				title={value === n ? 'Clear the rating' : `Rate ${n} star${n === 1 ? '' : 's'}`}
				onclick={() => onchange(value === n ? 0 : n)}
			>
				<Star class={cn(icon, value >= n ? 'fill-star text-star' : 'text-muted-foreground/40')} />
			</button>
		{/each}
	</div>
{:else if value > 0}
	<span class="inline-flex" role="img" aria-label="{value} stars">
		{#each [1, 2, 3, 4, 5] as n (n)}
			<Star class={cn(icon, value >= n ? 'fill-star text-star' : 'text-white/25')} />
		{/each}
	</span>
{/if}
