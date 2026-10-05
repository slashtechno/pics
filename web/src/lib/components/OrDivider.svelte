<script lang="ts">
	import { Separator } from '$lib/components/ui/separator';

	let { label = 'or' }: { label?: string } = $props();
</script>

<div class="flex items-center gap-3 text-sm text-muted-foreground">
	<Separator class="flex-1" />{label}<Separator class="flex-1" />
</div>
