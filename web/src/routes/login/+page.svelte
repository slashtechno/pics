<script lang="ts">
	import LoginForm from '$lib/auth/LoginForm.svelte';
	import Brand from '$lib/components/Brand.svelte';
	import PageShell from '$lib/components/PageShell.svelte';
</script>

<PageShell size="narrow" class="mt-[10vh]">
	<h1 class="text-center text-2xl"><Brand class="text-2xl" /></h1>
	<LoginForm />
</PageShell>
