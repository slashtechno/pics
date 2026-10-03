<script lang="ts">
	import type { Cull } from './cull.svelte';
	import { FILTERS } from './labels';
	import { cn } from '$lib/utils';

	// Plain buttons, not tabs: tabs would claim ←/→ for themselves and fight the photo shortcuts.
	let { cull }: { cull: Cull } = $props();
</script>

<div class="-mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0" role="group" aria-label="Filter">
	{#each FILTERS as f (f.id)}
		<button
			type="button"
			aria-pressed={cull.filter === f.id}
			disabled={f.id !== 'all' && cull.counts[f.id] === 0}
			onclick={() => cull.setFilter(f.id)}
			class={cn(
				'inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-3 text-sm whitespace-nowrap outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-40',
				cull.filter === f.id ? 'border-foreground bg-foreground text-background' : 'bg-card hover:bg-muted'
			)}
		>
			{f.label}<span class="text-xs tabular-nums opacity-60">{cull.counts[f.id]}</span>
		</button>
	{/each}
</div>
