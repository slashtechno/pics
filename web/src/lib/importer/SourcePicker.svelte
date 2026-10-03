<script lang="ts">
	import HardDrive from '@lucide/svelte/icons/hard-drive';
	import FormField from '$lib/components/FormField.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import type { Source } from './api';

	let { sources, onpick }: { sources: Source[]; onpick: (path: string) => void } = $props();
	let manual = $state('');
</script>

<div class="grid gap-4">
	{#if sources.length}
		<div class="grid gap-3 sm:grid-cols-2">
			{#each sources as s (s.path)}
				<button
					class="flex items-center gap-3 rounded-xl border p-4 text-left outline-none transition-colors hover:border-primary focus-visible:ring-3 focus-visible:ring-ring/50"
					onclick={() => onpick(s.path)}
				>
					<HardDrive class="size-8 shrink-0 text-muted-foreground" />
					<span class="grid min-w-0">
						<b class="truncate">{s.label}</b>
						<span class="truncate text-sm text-muted-foreground">{s.path}</span>
					</span>
				</button>
			{/each}
		</div>
	{:else}
		<p class="text-sm text-muted-foreground">No memory card found. Insert one, or type a folder below.</p>
	{/if}
	<form
		class="flex items-end gap-2"
		onsubmit={(e) => {
			e.preventDefault();
			if (manual.trim()) onpick(manual.trim());
		}}
	>
		<div class="flex-1">
			<FormField label="Or a folder on this computer">
				<Input bind:value={manual} placeholder="/Volumes/NIKON Z 30/DCIM" />
			</FormField>
		</div>
		<Button type="submit" variant="outline" disabled={!manual.trim()}>Use folder</Button>
	</form>
</div>
