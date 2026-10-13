<script lang="ts">
	// The ring is the cursor's unless the grid is picking, when the ring means picked and the cursor gets an outline.
	import Maximize2 from '@lucide/svelte/icons/maximize-2';
	import type { Snippet } from 'svelte';
	import PhotoImage from '$lib/components/PhotoImage.svelte';
	import { cn } from '$lib/utils';

	let {
		ref = $bindable(),
		src,
		alt,
		selected = false,
		cursor = false,
		selectable = false,
		photoId,
		tabindex,
		onfocus,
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
		/** Picked by hand (shown as a ring, and announced as pressed when `selectable`). */
		selected?: boolean;
		/** Where the keyboard cursor is; with `selectable` it is drawn apart from the picked ring. */
		cursor?: boolean;
		/** The grid is in pick mode: `selected` is meaningful (announce pressed/not). */
		selectable?: boolean;
		/** Lets the grid find this tile on screen (scrolling, ↑/↓ by position, giving focus back). */
		photoId?: number;
		tabindex?: number;
		onfocus?: (event: FocusEvent) => void;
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
	const active = $derived(selected || cursor);
</script>

<div bind:this={ref} data-photo-id={photoId} class="group/tile scroll-mt-32 scroll-mb-28 grid content-start gap-1.5">
	<div class="relative">
		<button
			type="button"
			aria-label={alt}
			aria-pressed={selectable ? selected : undefined}
			aria-current={cursor ? 'true' : undefined}
			data-cursor-surface
			{tabindex}
			{onfocus}
			{onclick}
			{ondblclick}
			class={cn(
				'relative block aspect-3/2 w-full touch-manipulation overflow-hidden rounded-lg bg-stage select-none focus-ring',
				(selectable ? selected : cursor) && 'ring-2 ring-primary ring-offset-2 ring-offset-background',
				selectable && cursor && 'outline-2 outline-offset-4 outline-dashed outline-foreground/70',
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
				{tabindex}
				onclick={onopen}
				class={cn(
					'absolute right-1.5 bottom-1.5 grid size-8 place-items-center rounded-md bg-black/65 text-white backdrop-blur-sm focus-ring [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/tile:opacity-100',
					!active && '[@media(hover:none)]:hidden',
					active && 'opacity-100'
				)}
			>
				<Maximize2 class="size-4" />
			</button>
		{/if}
	</div>
	{#if footer}{@render footer()}{/if}
</div>
