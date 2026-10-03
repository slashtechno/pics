<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Label } from '$lib/components/ui/label';
	import { RadioGroupItem } from '$lib/components/ui/radio-group';

	// One option in a RadioGroup, drawn as a card. Extra controls (like a star picker) go in `children`.
	let {
		value,
		title,
		description,
		trailing,
		children
	}: { value: string; title: string; description?: string; trailing?: string; children?: Snippet } = $props();
	const id = $props.id();
</script>

<Label
	for={id}
	class="flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors has-data-checked:border-primary has-data-checked:bg-muted/50"
>
	<RadioGroupItem {id} {value} class="mt-0.5" />
	<span class="grid flex-1 gap-0.5">
		<span class="flex justify-between gap-2">
			<span>{title}</span>
			{#if trailing}<span class="font-normal text-muted-foreground tabular-nums">{trailing}</span>{/if}
		</span>
		{#if description}<span class="text-xs font-normal text-muted-foreground">{description}</span>{/if}
		{#if children}<span class="font-normal">{@render children()}</span>{/if}
	</span>
</Label>
