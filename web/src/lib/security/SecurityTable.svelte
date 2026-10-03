<script lang="ts">
	import { dateTime } from '$lib/format';
	import Badge from '$lib/ui/Badge.svelte';
	import type { SecurityEventOut } from './api';
	import { ALERTS_EVERY_TIME, kindLabel } from './labels';

	let { events }: { events: SecurityEventOut[] } = $props();
</script>

<div class="wrap">
	<table>
		<thead><tr><th>When</th><th>What</th><th>IP</th><th>Detail</th></tr></thead>
		<tbody>
			{#each events as e, i (i)}
				<tr class:alerting={ALERTS_EVERY_TIME.has(e.kind)}>
					<td class="nowrap">{dateTime(e.at)}</td>
					<td>
						{#if ALERTS_EVERY_TIME.has(e.kind)}<Badge color="var(--danger)">alert</Badge>{/if}
						{kindLabel(e.kind)}
					</td>
					<td class="mono">{e.ip}</td>
					<td class="muted">{e.detail}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</div>

<style>
	.wrap {
		overflow-x: auto;
		border: 1px solid var(--border);
		border-radius: var(--radius-lg);
		background: var(--surface);
	}
	table {
		width: 100%;
		border-collapse: collapse;
		font-size: var(--text-sm);
	}
	th,
	td {
		text-align: left;
		padding: var(--space-2) var(--space-3);
		border-bottom: 1px solid var(--border);
		vertical-align: top;
	}
	th {
		background: var(--surface-2);
		font-weight: 600;
	}
	tr.alerting td {
		background: var(--danger-bg);
	}
	.nowrap {
		white-space: nowrap;
	}
	.mono {
		font-family: var(--mono);
	}
</style>
