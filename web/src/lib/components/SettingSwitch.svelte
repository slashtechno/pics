<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Label } from '$lib/components/ui/label';
	import { Switch } from '$lib/components/ui/switch';
	import { cn } from '$lib/utils';

	// `onchange` returns false (or throws) to say the save failed; the switch then flips back.
	// `compact` is the small inline form for toolbars; `label` can be a snippet for responsive text.
	let {
		checked = $bindable(false),
		label,
		hint,
		compact = false,
		onchange
	}: {
		checked?: boolean;
		label: string | Snippet;
		hint?: string;
		compact?: boolean;
		onchange?: (checked: boolean) => Promise<boolean | void> | boolean | void;
	} = $props();
	const id = $props.id();
	let busy = $state(false);

	async function changed(value: boolean) {
		busy = true;
		try {
			if ((await onchange?.(value)) === false) checked = !value;
		} catch {
			checked = !value;
		} finally {
			busy = false;
		}
	}
</script>

<div class={cn('flex justify-between', compact ? 'items-center gap-2' : 'items-start gap-4')}>
	<Label for={id} class={cn('grid cursor-pointer gap-0.5', compact ? 'font-normal' : 'font-medium')}>
		{#if typeof label === 'string'}{label}{:else}{@render label()}{/if}
		{#if hint}<span class="text-xs font-normal text-muted-foreground">{hint}</span>{/if}
	</Label>
	<Switch
		{id}
		bind:checked
		size={compact ? 'sm' : 'default'}
		disabled={busy}
		onCheckedChange={changed}
		class={cn(!compact && 'mt-0.5')}
	/>
</div>
