<script lang="ts">
	import Dialog from '$lib/ui/Dialog.svelte';
	import { SHORTCUTS } from './keyboard';

	let { open = $bindable(false) }: { open?: boolean } = $props();
</script>

<Dialog bind:open title="Keyboard shortcuts" wide>
	<dl>
		{#each SHORTCUTS as [keys, what] (keys)}
			<dt><kbd>{keys}</kbd></dt>
			<dd>{what}</dd>
		{/each}
	</dl>
</Dialog>

<style>
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: var(--space-2) var(--space-4);
		margin: 0;
	}
	dd {
		margin: 0;
	}
</style>
