<script lang="ts">
	import type { Snippet } from 'svelte';
	import * as AlertDialog from '$lib/components/ui/alert-dialog';
	import { Button } from '$lib/components/ui/button';

	// Keeps the dialog open while `onconfirm` runs, so the caller can show progress and any error.
	let {
		open = $bindable(false),
		title,
		children,
		confirmLabel,
		busyLabel,
		destructive = false,
		busy = false,
		confirmDisabled = false,
		onconfirm
	}: {
		open?: boolean;
		title: string;
		children: Snippet;
		confirmLabel: string;
		busyLabel?: string;
		destructive?: boolean;
		busy?: boolean;
		confirmDisabled?: boolean;
		onconfirm: () => void;
	} = $props();
</script>

<AlertDialog.Root bind:open>
	<AlertDialog.Content class="sm:max-w-md">
		<AlertDialog.Header>
			<AlertDialog.Title>{title}</AlertDialog.Title>
			<AlertDialog.Description>
				{#snippet child({ props })}<div {...props} class="grid gap-2 text-sm text-muted-foreground">{@render children()}</div>{/snippet}
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={busy}>Cancel</AlertDialog.Cancel>
			<Button variant={destructive ? 'destructive' : 'default'} disabled={busy || confirmDisabled} onclick={onconfirm}>
				{busy ? (busyLabel ?? confirmLabel) : confirmLabel}
			</Button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>
