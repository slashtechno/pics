<script lang="ts">
	import PhotoGrid from '$lib/components/PhotoGrid.svelte';
	import { Skeleton } from '$lib/components/ui/skeleton';
</script>

<PhotoGrid>
	{#each { length: 12 } as _, i (i)}<Skeleton class="aspect-3/2 rounded-lg" />{/each}
</PhotoGrid>
