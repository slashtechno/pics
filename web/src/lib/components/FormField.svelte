<script lang="ts">
	import type { Snippet } from 'svelte';
	import { Label } from '$lib/components/ui/label';

	// The label wraps the control, so no ids are needed to connect them.
	let { label, hint, error, children }: { label: string; hint?: string; error?: string; children: Snippet } = $props();
</script>

<div class="grid gap-1.5">
	<Label class="grid gap-1.5">
		<span>{label}</span>
		{@render children()}
	</Label>
	{#if error}
		<p class="text-xs text-destructive">{error}</p>
	{:else if hint}
		<p class="text-xs text-muted-foreground">{hint}</p>
	{/if}
</div>
