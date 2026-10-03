<script lang="ts">
	import { APP_NAME } from '$lib/app';
	import LoginForm from '$lib/auth/LoginForm.svelte';
</script>

<main class="page narrow">
	<h1>{APP_NAME}</h1>
	<LoginForm />
</main>

<style>
	.narrow {
		max-width: 400px;
		margin-top: 10vh;
	}
</style>
