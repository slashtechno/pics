<script lang="ts">
	import { page } from '$app/state';
	import SharePage from '$lib/share/SharePage.svelte';
</script>

<SharePage address={page.params.address!} />
