<script lang="ts">
	import { goto } from '$app/navigation';
	import { me } from '$lib/auth/api';
	import OwnerNav from '$lib/auth/OwnerNav.svelte';
	import { info } from '$lib/importer/api';
	import Spinner from '$lib/ui/Spinner.svelte';

	let { children } = $props();
	let ready = $state(false);

	// Owner pages: logged-in owner only. The importer serves the same app but only /import works there.
	async function guard() {
		try {
			if (await me()) ready = true;
			else await goto('/login');
		} catch {
			await info().then(() => goto('/import'), () => goto('/login'));
		}
	}

	$effect(() => {
		guard();
	});
</script>

{#if ready}
	<OwnerNav />
	{@render children()}
{:else}
	<div class="page"><Spinner /></div>
{/if}
