<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Folder from '@lucide/svelte/icons/folder';
	import FolderOpen from '@lucide/svelte/icons/folder-open';
	import HardDrive from '@lucide/svelte/icons/hard-drive';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { errorMessage } from '$lib/api/client';
	import FormField from '$lib/components/FormField.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { browse, type BrowseOut, type Source } from './api';

	let {
		sources,
		recents,
		busy,
		onpick
	}: { sources: Source[]; recents: string[]; busy: boolean; onpick: (path: string) => void } = $props();
	let manual = $state('');
	let browsing = $state<BrowseOut | null>(null);
	let error = $state('');

	const open = (path: string) => {
		browse(path).then(
			(b) => {
				browsing = b;
				error = '';
			},
			(e) => (error = errorMessage(e))
		);
	};
</script>

<div class="grid gap-4">
	{#if sources.length}
		<div class="grid gap-3 sm:grid-cols-2">
			{#each sources as s (s.path)}
				<button
					class="flex items-center gap-3 rounded-xl border p-4 text-left transition-colors hover:border-primary focus-ring disabled:opacity-50"
					disabled={busy}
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
	{:else if !browsing}
		<p class="text-sm text-muted-foreground">No memory card found. Insert one, or browse below for any folder.</p>
	{/if}

	{#if recents.length && !browsing}
		<div class="flex flex-wrap items-center gap-2">
			<span class="text-sm text-muted-foreground">Recent:</span>
			{#each recents as r (r)}
				<Button variant="outline" size="sm" disabled={busy} onclick={() => onpick(r)}>{r}</Button>
			{/each}
		</div>
	{/if}

	{#if browsing}
		{@const b = browsing}
		<div class="grid gap-3 rounded-xl border p-4">
			<div class="flex items-center justify-between gap-2">
				<Button
					variant="outline"
					size="sm"
					disabled={!b.parent}
					onclick={() => open(b.parent!)}><ArrowLeft />Up</Button
				>
				<b class="truncate font-mono text-sm">{b.path}</b>
			</div>
			{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
			<div class="max-h-64 overflow-y-auto">
				{#if b.dirs.length}
					<div class="grid gap-1">
						{#each b.dirs as d (d.path)}
							<button
								class="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-muted focus-ring"
								onclick={() => open(d.path)}
							>
								<Folder class="size-4 shrink-0 text-muted-foreground" />
								<span class="truncate">{d.label}</span>
							</button>
						{/each}
					</div>
				{:else}
					<p class="text-sm text-muted-foreground">No folders inside.</p>
				{/if}
			</div>
			<div class="flex gap-2">
				<Button variant="outline" size="sm" disabled={busy} onclick={() => onpick(b.path)}>
					<FolderOpen />Use this folder
				</Button>
				<Button variant="ghost" size="sm" onclick={() => (browsing = null)}>Close</Button>
			</div>
		</div>
	{:else}
		<div class="flex flex-wrap items-end gap-2">
			<Button variant="outline" onclick={() => open('')}><ChevronRight />Browse folders</Button>
			<form
				class="flex items-end gap-2"
				onsubmit={(e) => {
					e.preventDefault();
					if (manual.trim() && !busy) onpick(manual.trim());
				}}
			>
				<div class="flex-1 min-w-48">
					<FormField label="Or a folder on this computer">
						<Input bind:value={manual} placeholder="/Volumes/NIKON Z 30/DCIM" />
					</FormField>
				</div>
				<Button type="submit" variant="outline" disabled={busy || !manual.trim()}>Use folder</Button>
			</form>
		</div>
	{/if}
	{#if error && !browsing}
		<p class="text-sm text-destructive">{error}</p>
	{/if}
</div>