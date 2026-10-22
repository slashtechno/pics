<script lang="ts">
	import { thumbUrl } from './api';
	import type { Cull } from './cull.svelte';

	let { cull }: { cull: Cull } = $props();
	let strip = $state<HTMLElement>();
	const revs = $derived(new Map(cull.photos.map((p) => [p.id, p.preview_rev])));

	$effect(() => {
		void cull.cursor;
		strip?.querySelector('[aria-current="true"]')?.scrollIntoView({ inline: 'center', block: 'nearest' });
	});
</script>

<div bind:this={strip} class="flex gap-1 overflow-x-auto loupe-bar border-t p-2 [scrollbar-width:thin]">
	{#each cull.frameOrder as id (id)}
		<button
			aria-current={id === cull.cursor}
			aria-label="Go to photo"
			data-cursor-surface
			onclick={() => cull.goTo(id)}
			class="shrink-0 rounded-sm opacity-60 transition-opacity hover:opacity-100 focus-ring aria-[current=true]:opacity-100 aria-[current=true]:ring-2 aria-[current=true]:ring-primary"
		>
			<img src={thumbUrl(id, revs.get(id))} alt="" loading="lazy" class="block h-12 w-[4.5rem] rounded-sm object-cover" />
		</button>
	{/each}
</div>
