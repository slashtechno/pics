<script lang="ts">
	import Layers from '@lucide/svelte/icons/layers';
	import Kbd from '$lib/components/Kbd.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import { cn } from '$lib/utils';
	import type { Decision } from './api';
	import type { Cull } from './cull.svelte';
	import { DECISIONS, refusal } from './labels';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
</script>

<div class="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 border-t border-white/10 bg-black/40 px-3 py-2">
	<div class="grid w-full grid-cols-5 gap-1.5 sm:flex sm:w-auto">
		{#each Object.entries(DECISIONS) as [value, d] (value)}
			<Button
				variant="outline"
				size="sm"
				aria-pressed={p.decision === value}
				disabled={refusal(p, value as Decision) !== null}
				title="{d.explain} ({d.key})"
				class={cn('max-sm:h-11 max-sm:flex-col max-sm:px-0.5 max-sm:gap-0.5 max-sm:text-[11px]', p.decision === value && 'border-foreground bg-white/10')}
				onclick={() => cull.decide(value as Decision)}
			>
				<span class="flex items-center gap-1.5"><span class={cn('size-2 rounded-full', d.dot)}></span>{d.short}</span>
				<Kbd class="max-sm:hidden">{d.key}</Kbd>
			</Button>
		{/each}
	</div>
	<StarRating size="lg" value={p.rating} onchange={(v) => cull.rate(v)} />
	{#if cull.burst.length > 1}
		<Button variant="ghost" size="sm" onclick={() => cull.keepOnlyThis()} title="Keep this frame, reject the rest of the burst (K)">
			<Layers />Keep only this frame <Kbd class="max-md:hidden">K</Kbd>
		</Button>
	{/if}
</div>
