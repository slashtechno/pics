<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as Card from '$lib/components/ui/card';

	let { step, title, children }: { step?: number; title: string; children: Snippet } = $props();
</script>

<Card.Root>
	<Card.Header>
		<Card.Title class="flex items-center gap-2 text-base">
			{#if step}
				<span class="grid size-6 place-items-center rounded-full bg-primary text-xs text-primary-foreground">{step}</span>
			{/if}
			{title}
		</Card.Title>
	</Card.Header>
	<Card.Content class="grid gap-4">{@render children()}</Card.Content>
</Card.Root>
