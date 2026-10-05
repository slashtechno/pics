<script lang="ts" generics="T extends string">
	import { cn } from '$lib/utils';

	// A hint sits under the label, or becomes the tooltip when `compact`.
	let {
		options,
		value,
		onchange,
		label,
		compact = false,
		class: className
	}: {
		options: readonly { value: T; label: string; hint?: string }[];
		value: T;
		onchange: (value: T) => void;
		label: string;
		compact?: boolean;
		class?: string;
	} = $props();
</script>

<div
	role="radiogroup"
	aria-label={label}
	class={cn(
		'rounded-lg border',
		compact ? 'flex items-center gap-0.5 p-0.5' : 'grid auto-cols-fr grid-flow-col gap-1 p-1',
		className
	)}
>
	{#each options as o (o.value)}
		<button
			type="button"
			role="radio"
			aria-checked={value === o.value}
			title={compact ? o.hint : undefined}
			class={cn(
				'group focus-ring cursor-pointer rounded-md text-xs aria-checked:bg-foreground/90 aria-checked:text-background',
				compact ? 'px-2 py-1' : 'flex flex-col items-center gap-0.5 px-2 py-1.5 text-center'
			)}
			onclick={() => onchange(o.value)}
		>
			<span class={cn(!compact && 'font-medium')}>{o.label}</span>
			{#if !compact && o.hint}
				<span class="text-muted-foreground group-aria-checked:text-background/70">{o.hint}</span>
			{/if}
		</button>
	{/each}
</div>
