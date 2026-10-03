<script lang="ts">
	import { Label } from '$lib/components/ui/label';
	import { Switch } from '$lib/components/ui/switch';

	// `onchange` returns false (or throws) to say the save failed; the switch then flips back.
	let {
		checked = $bindable(false),
		label,
		hint,
		onchange
	}: {
		checked?: boolean;
		label: string;
		hint?: string;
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

<div class="flex items-start justify-between gap-4">
	<Label for={id} class="grid cursor-pointer gap-0.5 font-medium">
		{label}
		{#if hint}<span class="text-xs font-normal text-muted-foreground">{hint}</span>{/if}
	</Label>
	<Switch {id} bind:checked disabled={busy} onCheckedChange={changed} class="mt-0.5" />
</div>
