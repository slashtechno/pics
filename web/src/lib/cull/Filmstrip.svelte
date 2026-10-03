<script lang="ts">
	import { cn } from '$lib/utils';
	import { thumbUrl } from './api';
	import type { Cull } from './cull.svelte';

	let { cull }: { cull: Cull } = $props();
	let strip = $state<HTMLElement>();

	$effect(() => {
		void cull.cursor;
		strip?.querySelector('[aria-current="true"]')?.scrollIntoView({ inline: 'center', block: 'nearest' });
	});
</script>

<div bind:this={strip} class="flex gap-1 overflow-x-auto border-t border-white/10 bg-black/40 p-2 [scrollbar-width:thin]">
	{#each cull.order as id (id)}
		<button
			aria-current={id === cull.cursor}
			aria-label="Go to photo"
			onclick={() => (cull.cursor = id)}
			class={cn(
				'shrink-0 rounded-sm opacity-60 outline-none transition-opacity hover:opacity-100 focus-visible:ring-3 focus-visible:ring-ring/50 aria-[current=true]:opacity-100 aria-[current=true]:ring-2 aria-[current=true]:ring-primary'
			)}
		>
			<img src={thumbUrl(id)} alt="" loading="lazy" class="block h-12 w-[4.5rem] rounded-sm object-cover" />
		</button>
	{/each}
</div>
