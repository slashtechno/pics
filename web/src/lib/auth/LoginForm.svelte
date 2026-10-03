<script lang="ts">
	import { goto } from '$app/navigation';
	import { ApiError, errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import FormField from '$lib/components/FormField.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { Input } from '$lib/components/ui/input';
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

<Card.Root>
	<Card.Header><Card.Title class="text-base">Log in</Card.Title></Card.Header>
	<Card.Content>
		<form onsubmit={submit} class="grid gap-4">
			<FormField label="Password">
				<!-- svelte-ignore a11y_autofocus -->
				<Input type="password" bind:value={password} autocomplete="current-password" required autofocus />
			</FormField>
			{#if error}<Callout tone="error">{error}</Callout>{/if}
			<Button type="submit" size="lg" disabled={busy || !password}>Log in</Button>
		</form>
	</Card.Content>
</Card.Root>
