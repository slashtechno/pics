<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Field from '$lib/ui/Field.svelte';
	import type { Source } from './api';

	let { sources, onpick }: { sources: Source[]; onpick: (path: string) => void } = $props();
	let manual = $state('');
</script>

<div class="picker">
	{#if sources.length}
		<div class="cards">
			{#each sources as s (s.path)}
				<button class="card" onclick={() => onpick(s.path)}>
					<span class="icon">💾</span>
					<span><b>{s.label}</b><br /><span class="muted">{s.path}</span></span>
				</button>
			{/each}
		</div>
	{:else}
		<p class="muted">No memory card found. Insert one, or type a folder below.</p>
	{/if}
	<form
		onsubmit={(e) => {
			e.preventDefault();
			if (manual.trim()) onpick(manual.trim());
		}}
	>
		<Field label="Or a folder on this computer">
			<input bind:value={manual} placeholder="/Volumes/NIKON Z 30/DCIM" />
		</Field>
		<Button type="submit" disabled={!manual.trim()}>Use folder</Button>
	</form>
</div>

<style>
	.picker {
		display: grid;
		gap: var(--space-4);
	}
	.cards {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
		gap: var(--space-3);
	}
	.card {
		display: flex;
		gap: var(--space-3);
		align-items: center;
		text-align: left;
		padding: var(--space-4);
		border: 2px solid var(--border);
		border-radius: var(--radius-lg);
		background: var(--surface);
		cursor: pointer;
		font-size: var(--text-md);
	}
	.card:hover,
	.card:focus-visible {
		border-color: var(--accent);
	}
	.icon {
		font-size: 2rem;
	}
	form {
		display: grid;
		grid-template-columns: 1fr auto;
		gap: var(--space-2);
		align-items: end;
	}
</style>
