<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		tone = 'info',
		children,
		ondismiss
	}: { tone?: 'info' | 'warn' | 'error' | 'success'; children: Snippet; ondismiss?: () => void } = $props();
</script>

<div class="notice {tone}" role={tone === 'error' ? 'alert' : 'status'}>
	<div class="body">{@render children()}</div>
	{#if ondismiss}
		<button class="close" aria-label="Dismiss" onclick={ondismiss}>×</button>
	{/if}
</div>

<style>
	.notice {
		display: flex;
		gap: var(--space-3);
		align-items: flex-start;
		padding: var(--space-3) var(--space-4);
		border-radius: var(--radius);
		border-left: 4px solid;
	}
	.body {
		flex: 1;
	}
	.info {
		background: var(--info-bg);
		border-color: var(--info);
	}
	.warn {
		background: var(--warn-bg);
		border-color: var(--warn);
	}
	.error {
		background: var(--danger-bg);
		border-color: var(--danger);
	}
	.success {
		background: var(--ok-bg);
		border-color: var(--ok);
	}
	.close {
		border: 0;
		background: none;
		cursor: pointer;
		font-size: 1.2rem;
		line-height: 1;
		color: var(--muted);
	}
</style>
