<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ListFilter from '@lucide/svelte/icons/list-filter';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import type { Cull } from './cull.svelte';
	import { FILTERS } from './labels';

	let { cull }: { cull: Cull } = $props();
	const chosen = $derived(FILTERS.filter((f) => cull.filters.includes(f.id)));
	/** One filter reads by name, several as a count; the shown total is how many photos pass any of them. */
	const summary = $derived(chosen.length === 0 ? 'All' : chosen.length === 1 ? chosen[0].label : `${chosen.length} filters`);
</script>

<DropdownMenu.Root>
	<DropdownMenu.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant={chosen.length === 0 ? 'outline' : 'default'} size="sm" aria-label="Filter photos">
				<ListFilter />
				<span class="truncate">{summary}</span>
				<span class="text-xs tabular-nums opacity-60">{cull.filtered.length}</span>
				<ChevronDown class="opacity-60" />
			</Button>
		{/snippet}
	</DropdownMenu.Trigger>
	<DropdownMenu.Content align="start" class="min-w-52">
		<DropdownMenu.Item disabled={chosen.length === 0} onSelect={() => cull.clearFilters()}>
			All
			<span class="ml-auto pr-3 text-xs tabular-nums text-muted-foreground">{cull.photos.length}</span>
		</DropdownMenu.Item>
		{#each FILTERS as f (f.id)}
			<DropdownMenu.CheckboxItem
				checked={cull.filters.includes(f.id)}
				onCheckedChange={() => cull.toggleFilter(f.id)}
				disabled={cull.counts[f.id] === 0 && !cull.filters.includes(f.id)}
			>
				{f.label}
				<span class="ml-auto pr-3 text-xs tabular-nums text-muted-foreground">{cull.counts[f.id]}</span>
			</DropdownMenu.CheckboxItem>
		{/each}
	</DropdownMenu.Content>
</DropdownMenu.Root>
