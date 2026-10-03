<script lang="ts">
	import type { Component, Snippet } from 'svelte';

	// `action` is the clear next step: a button or link.
	let {
		title,
		icon: Icon,
		children,
		action
	}: { title: string; icon?: Component<{ class?: string }>; children?: Snippet; action?: Snippet } = $props();
</script>

<div class="grid justify-items-center gap-2 rounded-xl border border-dashed px-4 py-12 text-center">
	{#if Icon}<Icon class="size-8 text-muted-foreground" />{/if}
	<h3 class="font-medium">{title}</h3>
	{#if children}<div class="max-w-sm text-sm text-muted-foreground">{@render children()}</div>{/if}
	{#if action}<div class="mt-2">{@render action()}</div>{/if}
</div>
