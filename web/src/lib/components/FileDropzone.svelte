<script lang="ts">
	import type { Snippet } from 'svelte';
	import { cn } from '$lib/utils';

	// Click or drop one file. Used for the guest selfie.
	let {
		accept,
		busy = false,
		onfile,
		children
	}: { accept: string; busy?: boolean; onfile: (file: File) => void; children: Snippet } = $props();
	let input: HTMLInputElement;
	let over = $state(false);

	function take(file: File | undefined) {
		if (file && !busy) onfile(file);
	}
</script>

<input
	bind:this={input}
	type="file"
	{accept}
	hidden
	onchange={(e) => {
		take(e.currentTarget.files?.[0]);
		e.currentTarget.value = '';
	}}
/>
<button
	type="button"
	disabled={busy}
	class={cn(
		'grid w-full justify-items-center gap-1 rounded-xl border border-dashed px-4 py-6 text-center text-sm text-muted-foreground transition-colors outline-none hover:bg-muted/50 focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50',
		over && 'border-primary bg-muted/50'
	)}
	onclick={() => input.click()}
	ondragover={(e) => (e.preventDefault(), (over = true))}
	ondragleave={() => (over = false)}
	ondrop={(e) => (e.preventDefault(), (over = false), take(e.dataTransfer?.files[0]))}
>
	{@render children()}
</button>
