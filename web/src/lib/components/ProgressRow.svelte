<script lang="ts">
	import { Progress } from '$lib/components/ui/progress';

	let { value, max, label }: { value: number; max: number; label: string } = $props();
</script>

<div class="grid gap-1.5">
	<div class="flex justify-between text-sm">
		<span>{label}</span>
		<span class="text-muted-foreground tabular-nums">{value} / {max}</span>
	</div>
	<Progress {value} {max} aria-label={label} class="h-2" />
</div>
