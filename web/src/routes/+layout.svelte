<script lang="ts">
	import favicon from '$lib/assets/favicon.svg';
	import { APP_NAME } from '$lib/app';
	import { Toaster } from '$lib/components/ui/sonner';
	import '../app.css';

	let { children } = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>{APP_NAME}</title>
</svelte:head>

{@render children()}
<Toaster position="bottom-center" />
