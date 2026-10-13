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

	// A <form> so Enter confirms from anywhere in the dialog (a typed name included), and only when confirming is allowed right now.
	function submit(e: SubmitEvent) {
		e.preventDefault();
		if (!busy && !confirmDisabled) onconfirm();
	}
</script>

<AlertDialog.Root bind:open>
	<AlertDialog.Content class="sm:max-w-md">
		<form class="contents" onsubmit={submit}>
		<AlertDialog.Header>
			<AlertDialog.Title>{title}</AlertDialog.Title>
			<AlertDialog.Description>
				{#snippet child({ props })}<div {...props} class="grid gap-2 text-sm text-muted-foreground">{@render children()}</div>{/snippet}
			</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<!-- type is spelled out here too: bits-ui's Cancel has none, which would make it submit this form (the vendored ui/ copy sets it, but regenerating shadcn would drop that) -->
			<AlertDialog.Cancel type="button" disabled={busy}>Cancel</AlertDialog.Cancel>
			<Button type="submit" variant={destructive ? 'destructive' : 'default'} disabled={busy || confirmDisabled}>
				{busy ? (busyLabel ?? confirmLabel) : confirmLabel}
			</Button>
		</AlertDialog.Footer>
		</form>
	</AlertDialog.Content>
</AlertDialog.Root>
