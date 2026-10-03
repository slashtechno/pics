<script lang="ts">
	import ImageOff from '@lucide/svelte/icons/image-off';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { cn } from '$lib/utils';

	// An image that shows a skeleton until it has loaded, then fades in.
	let {
		src,
		alt,
		fit = 'cover',
		lazy = true,
		class: className,
		onerror
	}: { src: string; alt: string; fit?: 'cover' | 'contain'; lazy?: boolean; class?: string; onerror?: () => void } =
		$props();
	let loaded = $state(false);
	let failed = $state(false);
	let img = $state<HTMLImageElement>();

	// A cached image can finish loading before Svelte attaches onload
	$effect(() => {
		if (img?.complete && img.naturalWidth) loaded = true;
	});
</script>

{#key src}
	<div class={cn('relative size-full', className)}>
		{#if !loaded && !failed}<Skeleton class="absolute inset-0 rounded-none" />{/if}
		{#if failed}
			<div class="absolute inset-0 grid place-items-center text-muted-foreground"><ImageOff class="size-6" /></div>
		{:else}
			<img
				bind:this={img}
				{src}
				{alt}
				loading={lazy ? 'lazy' : 'eager'}
				draggable="false"
				class={cn(
					'size-full transition-opacity duration-150',
					fit === 'cover' ? 'object-cover' : 'object-contain',
					loaded ? 'opacity-100' : 'opacity-0'
				)}
				onload={() => (loaded = true)}
				onerror={() => ((failed = true), onerror?.())}
			/>
		{/if}
	</div>
{/key}
