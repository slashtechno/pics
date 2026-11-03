<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import FormField from '$lib/components/FormField.svelte';
	import OrDivider from '$lib/components/OrDivider.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { Input } from '$lib/components/ui/input';
	import { login, me } from './api';

	let password = $state('');
	let error = $state('');
	let busy = $state(false);
	let oidc = $state(false);

	// The password form works without this; the Tinyauth button appears only on a hub configured for it.
	onMount(async () => {
		try {
			oidc = (await me()).oidc ?? false;
		} catch {
			// Leave the button off: the form is still the way in.
		}
	});

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			await login(password);
			await goto('/');
		} catch (err) {
			error = errorMessage(err);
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
		{#if oidc}
			<div class="mt-4 grid gap-4">
				<OrDivider />
				<Button href="/api/auth/oidc/login" data-sveltekit-reload variant="outline" size="lg">
					Sign in with Tinyauth
				</Button>
			</div>
		{/if}
	</Card.Content>
</Card.Root>
