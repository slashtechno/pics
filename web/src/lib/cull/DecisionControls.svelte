<script lang="ts">
	import Kbd from '$lib/components/Kbd.svelte';
	import { Button } from '$lib/components/ui/button';
	import { cn } from '$lib/utils';
	import type { Cull } from './cull.svelte';
	import { choices } from './labels';

	/** The decision buttons for what the keys act on (`cull.targets`: the picked set, or the loupe's photo), so a button and its key change the same photos. */
	let { cull, class: className }: { cull: Cull; class?: string } = $props();
	const options = $derived(choices(cull.targets));
</script>

<div class={cn('flex items-center gap-1.5', className)}>
	{#each options as c (c.id)}
		<Button
			variant="outline"
			size="sm"
			aria-pressed={c.pressed}
			disabled={c.disabled}
			title={c.key ? `${c.explain} (${c.key})` : c.explain}
			class={cn('max-sm:h-11 max-sm:flex-col max-sm:px-0.5 max-sm:gap-0.5 max-sm:text-[11px]', c.pressed && 'border-foreground bg-white/10')}
			onclick={() => (c.id === 'restore' ? cull.restoreFromTrash() : c.id === 'leave' ? cull.leaveInTrash(cull.targets) : cull.decide(c.decision))}
		>
			<span class="flex items-center gap-1.5"><span class={cn('size-2 rounded-full', c.dot)}></span>{c.label}</span>
			{#if c.key}<Kbd class="max-sm:hidden">{c.key}</Kbd>{/if}
		</Button>
	{/each}
</div>
