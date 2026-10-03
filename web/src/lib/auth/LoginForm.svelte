<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, errorMessage } from '$lib/api/client';
	import Button from '$lib/ui/Button.svelte';
	import Card from '$lib/ui/Card.svelte';
	import Field from '$lib/ui/Field.svelte';
	import Notice from '$lib/ui/Notice.svelte';
	import { login } from './api';

	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			await login(password);
			await goto('/');
		} catch (err) {
			// The hub hides owner pages from anything that came through the tunnel
			error =
				err instanceof ApiError && err.status === 404
					? 'Owner pages only work on your home network or tailnet, not through the public link.'
					: errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<Card title="Log in">
	<form onsubmit={submit}>
		<Field label="Password">
			<!-- svelte-ignore a11y_autofocus -->
			<input type="password" bind:value={password} autocomplete="current-password" required autofocus />
		</Field>
		{#if error}<Notice tone="error">{error}</Notice>{/if}
		<Button variant="primary" type="submit" disabled={busy || !password}>Log in</Button>
	</form>
</Card>

<style>
	form {
		display: grid;
		gap: var(--space-3);
	}
</style>
