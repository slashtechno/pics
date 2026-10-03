<script lang="ts">
	import type { Snippet } from 'svelte';

	// Native <dialog>: focus trapping and Esc-to-close come from the browser.
	let {
		open = $bindable(false),
		title,
		children,
		actions,
		wide = false
	}: { open?: boolean; title: string; children: Snippet; actions?: Snippet; wide?: boolean } = $props();

	let el: HTMLDialogElement;

	$effect(() => {
		if (open && !el.open) el.showModal();
		if (!open && el.open) el.close();
	});
</script>

<dialog bind:this={el} class:wide onclose={() => (open = false)}>
	<h2>{title}</h2>
	<div class="body">{@render children()}</div>
	{#if actions}<footer>{@render actions()}</footer>{/if}
</dialog>

<style>
	dialog {
		border: 1px solid var(--border);
		border-radius: var(--radius-lg);
		background: var(--surface);
		color: var(--text);
		padding: var(--space-5);
		width: min(440px, calc(100vw - 32px));
		box-shadow: var(--shadow);
	}
	dialog.wide {
		width: min(640px, calc(100vw - 32px));
	}
	dialog::backdrop {
		background: rgb(0 0 0 / 45%);
	}
	h2 {
		font-size: var(--text-lg);
		margin-bottom: var(--space-3);
	}
	.body {
		display: grid;
		gap: var(--space-3);
	}
	footer {
		display: flex;
		justify-content: flex-end;
		gap: var(--space-2);
		margin-top: var(--space-5);
	}
</style>
