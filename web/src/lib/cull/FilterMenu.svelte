<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ListFilter from '@lucide/svelte/icons/list-filter';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import type { Cull } from './cull.svelte';
	import { FILTERS, type FilterId } from './labels';

	let { cull }: { cull: Cull } = $props();
	const current = $derived(FILTERS.find((f) => f.id === cull.filter)!);
</script>

<DropdownMenu.Root>
	<DropdownMenu.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant={cull.filter === 'all' ? 'outline' : 'default'} size="sm" aria-label="Filter photos">
				<ListFilter />
				<span class="truncate">{current.label}</span>
				<span class="text-xs tabular-nums opacity-60">{cull.counts[current.id]}</span>
				<ChevronDown class="opacity-60" />
			</Button>
		{/snippet}
	</DropdownMenu.Trigger>
	<DropdownMenu.Content align="start" class="min-w-52">
		<DropdownMenu.RadioGroup value={cull.filter} onValueChange={(v) => cull.setFilter(v as FilterId)}>
			{#each FILTERS as f (f.id)}
				<DropdownMenu.RadioItem value={f.id} disabled={f.id !== 'all' && cull.counts[f.id] === 0} closeOnSelect>
					{f.label}
					<span class="ml-auto pr-3 text-xs tabular-nums text-muted-foreground">{cull.counts[f.id]}</span>
				</DropdownMenu.RadioItem>
			{/each}
		</DropdownMenu.RadioGroup>
	</DropdownMenu.Content>
</DropdownMenu.Root>
