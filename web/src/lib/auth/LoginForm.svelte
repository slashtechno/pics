<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { errorMessage } from '$lib/api/client';
	import Callout from '$lib/components/Callout.svelte';
	import FormField from '$lib/components/FormField.svelte';
	import OrDivider from '$lib/components/OrDivider.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as Card from '$lib/components/ui/card';
	import { Input } from '$lib/components/ui/input';
	import { login, me } from './api';

	// Why a single sign-on attempt came back here: `_back_to_login` in hub/auth.py sends these.
	const SIGN_ON_ERRORS = new Map([
		['refused', "That account isn't allowed to log in here."],
		['expired', 'That sign-in expired or was interrupted. Try again.'],
		['unavailable', "The sign-on provider isn't answering. Try again later, or use the password."]
	]);

	let password = $state('');
	let error = $state(SIGN_ON_ERRORS.get(page.url.searchParams.get('error') ?? '') ?? '');
	let busy = $state(false);
	let oidc = $state(false);

	// The password form works without this; the single sign-on button appears only on a hub configured for it.
	onMount(() => {
		me().then(
			(r) => (oidc = r.oidc ?? false),
			() => {} // leave the button off: the form is still the way in
		);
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
					Sign in with single sign-on
				</Button>
			</div>
		{/if}
	</Card.Content>
</Card.Root>
