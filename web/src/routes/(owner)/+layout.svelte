<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { ApiError, errorMessage } from '$lib/api/client';
	import { health, me } from '$lib/auth/api';
	import OwnerNav from '$lib/auth/OwnerNav.svelte';
	import Callout from '$lib/components/Callout.svelte';
	import LoadingList from '$lib/components/LoadingList.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
	import Portfolio from '$lib/share/Portfolio.svelte';
	import { info } from '$lib/importer/api';

	let { children } = $props();
	let ready = $state(false);
	let publicSurface = $state(false);
	let loadError = $state('');

	// Owner pages: logged-in owner only. On the public/guest surface this app has no login at all, so
	// that visitor gets the portfolio and any /login or /import URL goes home. The importer serves the
	// same app but only /import works there.
	async function checkLogin() {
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
		} catch (e) {
			// The importer serves this app without /api/auth/me, so a failed `me` there is normal.
			const onImporter = await info().then(() => true, () => false);
			if (onImporter) await goto('/import');
			else if (e instanceof ApiError && e.status === 401) await goto('/login');
			else loadError = errorMessage(e);
		}
	}

	$effect(() => {
		checkLogin();
	});

	// Asked once the owner is in; fixing the cause and reloading clears it. A failed check just shows no banner.
	let storageDown = $state(false);
	$effect(() => {
		if (ready) health().then((h) => (storageDown = !h.storage_ok), () => {});
	});
</script>

{#if ready}
	<OwnerNav />
	{#if storageDown}
		<PageShell>
			<Callout tone="error" title="The hub can't read the photo storage">
				Thumbnails still show, but zooming, exporting and applying decisions will fail. Check that copyparty is running and that COPYPARTY_ROOT, COPYPARTY_PASSWORD and the account's permissions are right.
			</Callout>
		</PageShell>
	{/if}
	{@render children()}
{:else if publicSurface && page.url.pathname === '/'}
	<Portfolio />
{:else if loadError}
	<PageShell><Callout tone="error" title="Couldn't reach the hub">{loadError}</Callout></PageShell>
{:else}
	<PageShell><LoadingList rows={2} /></PageShell>
{/if}
