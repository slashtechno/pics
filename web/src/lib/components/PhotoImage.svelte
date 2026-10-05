<script lang="ts">
	import ImageOff from '@lucide/svelte/icons/image-off';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { cn } from '$lib/utils';

	// An image that shows a skeleton until it has loaded, then fades in — and tries again if the first
	// attempt failed. A refused request (a rate limit, a blip on a bad connection) must not leave a
	// hole in someone's gallery, so two retries with a little backoff come first, and the "can't show
	// this" icon last.
	// Patient on purpose: a rate limit that just closed has a whole screenful of images waiting behind
	// it, and a bucket refills at a fixed rate — so the last try is ~8s in, by which time a screen has
	// had its turn. Two quick tries would give up while the bucket was still filling.
	const RETRY_MS = [700, 2000, 5000];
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
	let tries = $state(0);
	let attempt = $state(''); // a cache-buster, so a retry asks again instead of reusing the failure

	// A cached image can finish loading before Svelte attaches onload
	$effect(() => {
		if (img?.complete && img.naturalWidth) loaded = true;
	});

	// A new photo starts over: whatever went wrong belonged to the last one.
	$effect(() => {
		void src;
		loaded = failed = false;
		tries = 0;
		attempt = '';
	});

	function retry() {
		if (tries < RETRY_MS.length) {
			setTimeout(
				() => {
					tries += 1;
					attempt = `?retry=${tries}`;
				},
				RETRY_MS[tries]
			);
			return;
		}
		failed = true;
		onerror?.();
	}
</script>

{#key src + attempt}
	<div class={cn('relative size-full', className)}>
		{#if !loaded && !failed}<Skeleton class="absolute inset-0 rounded-none" />{/if}
		{#if failed}
			<div class="absolute inset-0 grid place-items-center text-muted-foreground"><ImageOff class="size-6" /></div>
		{:else}
			<img
				bind:this={img}
				src={src + attempt}
				{alt}
				loading={lazy ? 'lazy' : 'eager'}
				draggable="false"
				class={cn(
					'size-full transition-opacity duration-150',
					fit === 'cover' ? 'object-cover' : 'object-contain',
					loaded ? 'opacity-100' : 'opacity-0'
				)}
				onload={() => (loaded = true)}
				onerror={retry}
			/>
		{/if}
	</div>
{/key}
