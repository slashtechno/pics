<script lang="ts">
	import Pill from '$lib/components/Pill.svelte';
	import * as Table from '$lib/components/ui/table';
	import { dateTime } from '$lib/format';
	import type { SecurityEventOut } from './api';
	import { kindLabel } from './labels';

	let { events }: { events: SecurityEventOut[] } = $props();
</script>

<div class="rounded-xl border bg-card">
	<Table.Root>
		<Table.Header>
			<Table.Row>
				<Table.Head>When</Table.Head>
				<Table.Head>What</Table.Head>
				<Table.Head>IP</Table.Head>
				<Table.Head>Detail</Table.Head>
			</Table.Row>
		</Table.Header>
		<Table.Body>
			{#each events as e, i (i)}
				<Table.Row class={e.alerted ? 'bg-destructive/5' : ''}>
					<Table.Cell class="whitespace-nowrap">{dateTime(e.at)}</Table.Cell>
					<Table.Cell>
						{#if e.alerted}<Pill dot="bg-d-reject" class="mr-1.5">alert</Pill>{/if}
						{kindLabel(e.kind)}
					</Table.Cell>
					<Table.Cell class="font-mono text-xs">{e.ip}</Table.Cell>
					<Table.Cell class="whitespace-normal text-muted-foreground">{e.detail}</Table.Cell>
				</Table.Row>
			{/each}
		</Table.Body>
	</Table.Root>
</div>
