<script lang="ts">
	import ImageOff from '@lucide/svelte/icons/image-off';
	import { Skeleton } from '$lib/components/ui/skeleton';
	import { cn } from '$lib/utils';

	// Shows a skeleton until loaded. A failed load retries twice with backoff, then shows the failure icon.
	// Reads aren't rate-limited (hub/ratelimit.py), so the retries are for flaky guest connections.
	const RETRY_MS = [800, 2500];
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
	let retryTimer: ReturnType<typeof setTimeout> | undefined;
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
		return () => clearTimeout(retryTimer);
	});

	function retry() {
		if (tries < RETRY_MS.length) {
			retryTimer = setTimeout(
				() => {
					tries += 1;
					attempt = `${src.includes('?') ? '&' : '?'}retry=${tries}`; // previews already carry ?v=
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
