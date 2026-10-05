<script lang="ts">
	import Star from '@lucide/svelte/icons/star';
	import { plural } from '$lib/format';
	import { cn } from '$lib/utils';

	// Read-only when `onchange` is missing. As a picker, clicking the current rating again clears it —
	// said out loud in the title, because a control that looks inert is a control nobody clears with.
	let {
		value,
		onchange,
		size = 'sm',
		label = 'Rating'
	}: { value: number; onchange?: (value: number) => void; size?: 'sm' | 'lg'; label?: string } = $props();
	const icon = $derived(size === 'lg' ? 'size-6' : 'size-3');
</script>

{#if onchange}
	<div class="inline-flex" role="group" aria-label={label}>
		{#each [1, 2, 3, 4, 5] as n (n)}
			<button
				type="button"
				class="rounded p-1 focus-ring"
				aria-label={plural(n, 'star')}
				aria-pressed={value >= n}
				title={value === n ? 'Clear the rating' : `Rate ${plural(n, 'star')}`}
				onclick={() => onchange(value === n ? 0 : n)}
			>
				<Star class={cn(icon, value >= n ? 'fill-star text-star' : 'text-muted-foreground/40')} />
			</button>
		{/each}
	</div>
{:else if value > 0}
	<span class="inline-flex" role="img" aria-label={plural(value, 'star')}>
		{#each [1, 2, 3, 4, 5] as n (n)}
			<Star class={cn(icon, value >= n ? 'fill-star text-star' : 'text-white/25')} />
		{/each}
	</span>
{/if}
