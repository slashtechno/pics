<script lang="ts">
	import Maximize2 from '@lucide/svelte/icons/maximize-2';
	import type { Snippet } from 'svelte';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { cn } from '$lib/utils';

	// One photo in a grid. Slots: `badges` (bottom-left), `corner` (top-right), `footer` (below the photo).
	let {
		ref = $bindable(),
		src,
		alt,
		selected = false,
		dimmed = false,
		stacked = false,
		fit = 'cover',
		onclick,
		ondblclick,
		onopen,
		badges,
		corner,
		footer
	}: {
		ref?: HTMLElement;
		src: string;
		alt: string;
		selected?: boolean;
		dimmed?: boolean;
		stacked?: boolean;
		fit?: 'cover' | 'contain';
		onclick?: (event: MouseEvent) => void;
		ondblclick?: (event: MouseEvent) => void;
		onopen?: () => void;
		badges?: Snippet;
		corner?: Snippet;
		footer?: Snippet;
	} = $props();
</script>

<div bind:this={ref} class="group/tile grid content-start gap-1.5">
	<div class="relative">
		<button
			type="button"
			aria-label={alt}
			aria-pressed={selected}
			{onclick}
			{ondblclick}
			class={cn(
				'relative block aspect-3/2 w-full overflow-hidden rounded-lg bg-stage outline-none select-none focus-visible:ring-3 focus-visible:ring-ring/50',
				selected && 'ring-2 ring-primary ring-offset-2 ring-offset-background',
				stacked &&
					'shadow-[3px_-3px_0_-1px_var(--background),3px_-3px_0_0_var(--border),6px_-6px_0_-1px_var(--background),6px_-6px_0_0_var(--border)]'
			)}
		>
			<PhotoImage {src} {alt} {fit} class={cn('transition duration-150', dimmed && 'opacity-35 grayscale')} />
			{#if badges}<span class="absolute bottom-1.5 left-1.5 flex flex-wrap gap-1">{@render badges()}</span>{/if}
			{#if corner}<span class="absolute top-1.5 right-1.5 flex">{@render corner()}</span>{/if}
		</button>
		{#if onopen}
			<button
				type="button"
				aria-label="Open {alt}"
				onclick={onopen}
				class={cn(
					'absolute right-1.5 bottom-1.5 grid size-8 place-items-center rounded-md bg-black/65 text-white outline-none backdrop-blur-sm focus-visible:ring-3 focus-visible:ring-ring/50 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/tile:opacity-100',
					!selected && '[@media(hover:none)]:hidden',
					selected && 'opacity-100'
				)}
			>
				<Maximize2 class="size-4" />
			</button>
		{/if}
	</div>
	{#if footer}{@render footer()}{/if}
</div>
