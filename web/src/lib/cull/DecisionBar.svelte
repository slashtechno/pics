<script lang="ts">
	import Layers from '@lucide/svelte/icons/layers';
	import Kbd from '$lib/components/Kbd.svelte';
	import StarRating from '$lib/components/StarRating.svelte';
	import { Button } from '$lib/components/ui/button';
	import type { Cull } from './cull.svelte';
	import DecisionControls from './DecisionControls.svelte';
	import { KEY } from './keyboard';
	import { isInTrash } from './labels';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
</script>

<div class="flex flex-wrap items-center justify-center gap-x-4 gap-y-2 loupe-bar border-t px-3 py-2">
	<DecisionControls {cull} class="w-full auto-cols-fr grid-flow-col max-sm:grid sm:w-auto" />
	<!-- A photo in the trash takes only a restore, so a star or a burst pick has nothing to do there. -->
	{#if !isInTrash(p)}
		<StarRating size="lg" value={p.rating} onchange={(v) => cull.rate(v)} />
		{#if cull.burst.length > 1}
			<Button variant="ghost" size="sm" onclick={() => cull.keepOnlyThis()} title="Keep this frame, reject the rest of the burst ({KEY.keepOnly})">
				<Layers />Keep only this frame <Kbd class="max-md:hidden">{KEY.keepOnly}</Kbd>
			</Button>
		{/if}
	{/if}
</div>
