<script lang="ts">
	import type { Snippet } from 'svelte';

	// `color` is any CSS colour, usually a token like var(--d-reject)
	let { color = 'var(--muted)', solid = false, children }: { color?: string; solid?: boolean; children: Snippet } =
		$props();
</script>

<span class="badge" class:solid style:--c={color}>{@render children()}</span>

<style>
	.badge {
		display: inline-flex;
		align-items: center;
		gap: 3px;
		padding: 1px 7px;
		border-radius: 999px;
		font-size: 0.72rem;
		font-weight: 650;
		line-height: 1.5;
		white-space: nowrap;
		color: var(--c);
		border: 1px solid var(--c);
		background: color-mix(in srgb, var(--c) 12%, var(--surface));
	}
	.solid {
		color: #fff;
		background: var(--c);
	}
</style>
