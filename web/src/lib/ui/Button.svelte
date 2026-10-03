<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';

	type Props = HTMLButtonAttributes & {
		variant?: 'primary' | 'secondary' | 'danger' | 'ghost';
		size?: 'sm' | 'md' | 'lg';
		href?: string;
		download?: boolean;
		children: Snippet;
	};
	let { variant = 'secondary', size = 'md', href, download, children, type = 'button', ...rest }: Props = $props();
</script>

{#if href}
	<a class="btn {variant} {size}" {href} {download}>{@render children()}</a>
{:else}
	<button class="btn {variant} {size}" {type} {...rest}>{@render children()}</button>
{/if}

<style>
	.btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: var(--space-2);
		border: 1px solid transparent;
		border-radius: var(--radius);
		cursor: pointer;
		font-weight: 550;
		text-decoration: none;
		white-space: nowrap;
		transition: filter 0.1s, background 0.1s;
	}
	.btn:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}
	.btn:not(:disabled):hover {
		filter: brightness(1.08);
	}
	.btn:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}
	.sm {
		padding: 4px 10px;
		font-size: var(--text-sm);
	}
	.md {
		padding: 8px 14px;
	}
	.lg {
		padding: 12px 20px;
		font-size: var(--text-lg);
	}
	.primary {
		background: var(--accent);
		color: var(--accent-text);
	}
	.secondary {
		background: var(--surface);
		border-color: var(--border);
		color: var(--text);
	}
	.danger {
		background: var(--danger);
		color: #fff;
	}
	.ghost {
		background: transparent;
		color: var(--text);
	}
	.ghost:not(:disabled):hover {
		background: var(--surface-2);
		filter: none;
	}
</style>
