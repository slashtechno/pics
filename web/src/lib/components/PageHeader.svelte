<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		title,
		description,
		actions
	}: { title: string; description?: string | Snippet; actions?: Snippet } = $props();
</script>

<header class="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
	<div class="grid min-w-0 gap-1">
		<h1 class="truncate text-2xl font-semibold tracking-tight">{title}</h1>
		{#if typeof description === 'string'}
			<p class="max-w-prose text-sm text-muted-foreground">{description}</p>
		{:else if description}
			<div class="text-sm text-muted-foreground">{@render description()}</div>
		{/if}
	</div>
	{#if actions}<div class="flex flex-wrap items-center gap-2">{@render actions()}</div>{/if}
</header>
