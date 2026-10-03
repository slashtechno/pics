<script lang="ts">
	import type { Snippet } from 'svelte';

	// Wraps one input/select with its label, hint and error, so forms look the same everywhere.
	let { label, hint, error, children }: { label: string; hint?: string; error?: string; children: Snippet } =
		$props();
</script>

<label class="field">
	<span class="label">{label}</span>
	{@render children()}
	{#if error}<span class="error">{error}</span>{:else if hint}<span class="hint">{hint}</span>{/if}
</label>

<style>
	.field {
		display: grid;
		gap: var(--space-1);
	}
	.label {
		font-weight: 550;
		font-size: var(--text-sm);
	}
	.hint {
		color: var(--muted);
		font-size: var(--text-sm);
	}
	.error {
		color: var(--danger);
		font-size: var(--text-sm);
	}
	.field :global(input:not([type='checkbox'])),
	.field :global(select) {
		width: 100%;
		padding: 8px 10px;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
	}
	.field :global(input:focus-visible),
	.field :global(select:focus-visible) {
		outline: 2px solid var(--accent);
		outline-offset: 0;
	}
</style>
