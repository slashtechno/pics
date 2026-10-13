<script lang="ts">
	import Kbd from '$lib/components/Kbd.svelte';
	import * as Dialog from '$lib/components/ui/dialog';
	import { helpRows } from '$lib/keys';
	import { BINDINGS } from './keyboard';

	let { open = $bindable(false) }: { open?: boolean } = $props();
</script>

<Dialog.Root bind:open>
	<Dialog.Content class="sm:max-w-xl">
		<Dialog.Header><Dialog.Title>Keyboard shortcuts</Dialog.Title></Dialog.Header>
		<dl class="grid grid-cols-[max-content_1fr] items-center gap-x-4 gap-y-2 text-sm">
			{#each helpRows(BINDINGS) as [keys, what] (keys)}
				<dt><Kbd>{keys}</Kbd></dt>
				<dd>{what}</dd>
			{/each}
		</dl>
	</Dialog.Content>
</Dialog.Root>
