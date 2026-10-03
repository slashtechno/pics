<script lang="ts">
	import { Skeleton } from '$lib/components/ui/skeleton';

	let { rows = 3, class: className = 'h-24' }: { rows?: number; class?: string } = $props();
</script>

<div class="grid gap-3" role="status" aria-label="Loading">
	{#each { length: rows } as _, i (i)}<Skeleton class={className} />{/each}
</div>
