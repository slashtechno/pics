<script lang="ts">
	import type { Snippet } from 'svelte';

	let { title, children }: { title: string; children?: Snippet } = $props();
</script>

<div class="empty">
	<h3>{title}</h3>
	{#if children}<div class="muted">{@render children()}</div>{/if}
</div>

<style>
	.empty {
		text-align: center;
		padding: var(--space-6) var(--space-4);
		border: 1px dashed var(--border);
		border-radius: var(--radius-lg);
		display: grid;
		gap: var(--space-2);
	}
</style>
