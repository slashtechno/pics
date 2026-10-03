<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { APP_NAME } from '$lib/app';
	import Button from '$lib/ui/Button.svelte';
	import { logout } from './api';

	async function signOut() {
		await logout();
		await goto('/login');
	}
</script>

<nav>
	<a class="brand" href="/">{APP_NAME}</a>
	<a href="/" class:active={page.url.pathname === '/' || page.url.pathname.startsWith('/events')}>Events</a>
	<a href="/security" class:active={page.url.pathname === '/security'}>Security</a>
	<span class="spacer"></span>
	<Button variant="ghost" size="sm" onclick={signOut}>Log out</Button>
</nav>

<style>
	nav {
		display: flex;
		align-items: center;
		gap: var(--space-4);
		padding: var(--space-2) var(--space-4);
		border-bottom: 1px solid var(--border);
		background: var(--surface);
		position: sticky;
		top: 0;
		z-index: 10;
	}
	a {
		color: var(--muted);
		text-decoration: none;
		font-weight: 550;
	}
	a.active,
	a:hover {
		color: var(--text);
	}
	.brand {
		color: var(--text);
		font-weight: 800;
		letter-spacing: -0.02em;
	}
	.spacer {
		flex: 1;
	}
</style>
