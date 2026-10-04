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
	let publicSurface = $state(false);

	// Owner pages: logged-in owner only. On the public/guest surface this app has no login at all, so
	// that visitor gets the portfolio and any /login or /import URL goes home. The importer serves the
	// same app but only /import works there.
	async function guard() {
		try {
			const who = await me();
			if (who.owner) {
				ready = true;
			} else if (who.public_surface) {
				publicSurface = true;
				if (page.url.pathname !== '/') await goto('/');
			} else {
				await goto('/login'); // the owner's own app: log in; the portfolio lives on the public surface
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
{:else if publicSurface && page.url.pathname === '/'}
	<Portfolio />
{:else}
	<PageShell><LoadingList rows={2} /></PageShell>
{/if}
