<script lang="ts">
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { me } from '$lib/auth/api';
	import OwnerNav from '$lib/auth/OwnerNav.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import Portfolio from '$lib/share/Portfolio.svelte';
	import { info } from '$lib/importer/api';

	let { children } = $props();
	let ready = $state(false);
	let stranger = $state(false);

	// Owner pages: logged-in owner only. The importer serves the same app but only /import works there.
	// A stranger at '/' gets the portfolio instead of the login form.
	async function guard() {
		try {
			if (await me()) {
				ready = true;
			} else {
				stranger = true;
				if (page.url.pathname !== '/') await goto('/login');
			}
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
{:else if stranger && page.url.pathname === '/'}
	<Portfolio />
{:else}
	<PageShell><LoadingList rows={2} /></PageShell>
{/if}
