<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import { today } from '$lib/format';
	import Button from '$lib/ui/Button.svelte';
	import Field from '$lib/ui/Field.svelte';
	import Notice from '$lib/ui/Notice.svelte';

	// Shared by the hub's events page and the import page, which create events through different APIs.
	let {
		create,
		submitLabel = 'Create event'
	}: { create: (name: string, date: string) => Promise<unknown>; submitLabel?: string } = $props();

	let name = $state('');
	let date = $state(today());
	let error = $state('');
	let busy = $state(false);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			await create(name.trim(), date);
			name = '';
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<form onsubmit={submit}>
	<Field label="Event name" hint="Becomes the folder name on the NAS, e.g. “2026-10-03 Championship game”.">
		<input bind:value={name} required placeholder="Championship game" />
	</Field>
	<Field label="Date">
		<input type="date" bind:value={date} required />
	</Field>
	{#if error}<Notice tone="error">{error}</Notice>{/if}
	<div><Button variant="primary" type="submit" disabled={busy || !name.trim()}>{submitLabel}</Button></div>
</form>

<style>
	form {
		display: grid;
		gap: var(--space-3);
	}
</style>
