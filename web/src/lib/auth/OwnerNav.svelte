<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import LogOut from '@lucide/svelte/icons/log-out';
	import Brand from '$lib/components/Brand.svelte';
	import ThemeToggle from '$lib/components/ThemeToggle.svelte';
	import { Button } from '$lib/components/ui/button';
	import { errorMessage } from '$lib/api/client';
	import { notify } from '$lib/toast';
	import { cn } from '$lib/utils';
	import { logout } from './api';

	async function signOut() {
		try {
			await logout();
			await goto('/login');
		} catch (e) {
			notify('error', errorMessage(e));
		}
	}

	const links = $derived([
		{ href: '/', label: 'Events', active: page.url.pathname === '/' || page.url.pathname.startsWith('/events') },
		{ href: '/security', label: 'Security', active: page.url.pathname === '/security' },
		{ href: '/settings', label: 'Settings', active: page.url.pathname === '/settings' }
	]);
</script>

<nav class="sticky top-0 z-20 flex h-14 items-center gap-1 border-b bg-background/90 px-4 backdrop-blur sm:px-6">
	<a href="/" class="mr-3 rounded-md focus-ring"><Brand /></a>
	{#each links as l (l.href)}
		<a
			href={l.href}
			aria-current={l.active ? 'page' : undefined}
			class={cn(
				'rounded-md px-2.5 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground focus-ring',
				l.active && 'bg-muted text-foreground'
			)}>{l.label}</a
		>
	{/each}
	<span class="flex-1"></span>
	<ThemeToggle />
	<Button variant="ghost" size="icon" aria-label="Log out" onclick={signOut}><LogOut /></Button>
</nav>
