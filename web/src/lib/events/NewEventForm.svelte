<script lang="ts">
	import Callout from '$lib/components/Callout.svelte';
	import FormField from '$lib/components/FormField.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { errorMessage } from '$lib/api/client';
	import { today } from '$lib/format';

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

<form onsubmit={submit} class="grid gap-4">
	<FormField label="Event name" hint="Becomes the folder name on the NAS, e.g. “2026-10-03 Championship game”.">
		<Input bind:value={name} required placeholder="Championship game" />
	</FormField>
	<FormField label="Date">
		<Input type="date" bind:value={date} required />
	</FormField>
	{#if error}<Callout tone="error">{error}</Callout>{/if}
	<div><Button type="submit" disabled={busy || !name.trim()}>{submitLabel}</Button></div>
</form>
