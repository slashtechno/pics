<script lang="ts">
	let { label, value }: { label: string; value: string | number } = $props();
</script>

<div class="grid">
	<span class="text-lg leading-tight font-semibold tabular-nums">{value}</span>
	<span class="text-xs text-muted-foreground">{label}</span>
</div>
