<script lang="ts">
	let { value, max, label }: { value: number; max: number; label: string } = $props();
	const pct = $derived(max > 0 ? Math.min(100, (value / max) * 100) : 0);
</script>

<div class="progress">
	<div class="row"><span>{label}</span><span class="muted">{value} / {max}</span></div>
	<div class="bar" role="progressbar" aria-valuenow={value} aria-valuemax={max} aria-label={label}>
		<div class="fill" style:width="{pct}%"></div>
	</div>
</div>

<style>
	.progress {
		display: grid;
		gap: var(--space-1);
	}
	.row {
		display: flex;
		justify-content: space-between;
		font-size: var(--text-sm);
	}
	.bar {
		height: 8px;
		border-radius: 999px;
		background: var(--surface-2);
		overflow: hidden;
	}
	.fill {
		height: 100%;
		background: var(--accent);
		transition: width 0.3s;
	}
</style>
