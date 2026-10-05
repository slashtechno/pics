<script lang="ts">
	import Keyboard from '@lucide/svelte/icons/keyboard';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import SquareCheckBig from '@lucide/svelte/icons/square-check-big';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import Kbd from '$lib/components/Kbd.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { Label } from '$lib/components/ui/label';
	import { Switch } from '$lib/components/ui/switch';
	import type { Cull } from './cull.svelte';
	import FilterMenu from './FilterMenu.svelte';
	import { hasJpeg, isKept } from './labels';
	import { SORTS } from '$lib/sort';

	let { cull, onhelp }: { cull: Cull; onhelp: () => void } = $props();

	// Bulk actions act on the photos the current filter shows; the dialog states the exact count first.
	type Bulk = 'jpeg' | 'share';
	let confirming = $state<Bulk>('jpeg');
	let open = $state(false);
	const toJpeg = $derived(cull.filtered.filter((p) => p.decision === 'undecided' && hasJpeg(p)).length);
	const toShare = $derived(cull.filtered.filter((p) => isKept(p) && !p.shared).length);

	function ask(kind: Bulk) {
		confirming = kind;
		open = true;
	}

	async function run() {
		open = false;
		if (confirming === 'jpeg') await cull.undecidedToJpeg();
		else await cull.shareAllKept();
	}
</script>

<div class="sticky top-14 z-10 -mx-4 grid gap-2 bg-background/90 px-4 py-2 backdrop-blur sm:-mx-6 sm:px-6">
	<div class="flex flex-wrap items-center gap-x-3 gap-y-2">
		<FilterMenu {cull} />
		<Button
			variant={cull.picking ? 'default' : 'outline'}
			size="sm"
			onclick={() => (cull.picking ? cull.stopPicking() : cull.startPicking())}
		>
			<SquareCheckBig />Select
		</Button>
		<DropdownMenu.Root>
			<DropdownMenu.Trigger>
				{#snippet child({ props })}
					<Button {...props} variant="outline" size="sm"><ListChecks /><span class="max-sm:sr-only">Bulk actions</span></Button>
				{/snippet}
			</DropdownMenu.Trigger>
			<DropdownMenu.Content align="start">
				<DropdownMenu.Item disabled={!toJpeg} onSelect={() => ask('jpeg')}>
					Mark {toJpeg} undecided as JPEG only
				</DropdownMenu.Item>
				<DropdownMenu.Item disabled={!toShare} onSelect={() => ask('share')}>Share {toShare} kept</DropdownMenu.Item>
			</DropdownMenu.Content>
		</DropdownMenu.Root>
		<div class="flex items-center gap-2">
			<Switch id="advance" bind:checked={cull.autoAdvance} size="sm" />
			<Label for="advance" class="font-normal">Advance<span class="max-sm:hidden"> after deciding</span></Label>
		</div>
		<div role="radiogroup" aria-label="Sort order" class="flex items-center gap-0.5 rounded-lg border p-0.5">
			{#each SORTS as s (s.value)}
				<button
					type="button"
					role="radio"
					aria-checked={cull.sort === s.value}
					title={s.hint}
					class="cursor-pointer rounded-md px-2 py-1 text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50 aria-checked:bg-foreground/90 aria-checked:text-background"
					onclick={() => cull.setSort(s.value)}
				>{s.label}</button>
			{/each}
		</div>
		<Button variant="ghost" size="sm" class="ml-auto max-md:hidden" onclick={onhelp}>
			<Keyboard />Shortcuts <Kbd>?</Kbd>
		</Button>
	</div>
</div>

<ConfirmDialog
	bind:open
	title={confirming === 'share' ? 'Share these photos?' : 'Mark these JPEG only?'}
	confirmLabel={confirming === 'share' ? `Share ${toShare}` : `Mark ${toJpeg}`}
	onconfirm={run}
>
	{#if confirming === 'share'}
		<p>
			<b class="text-foreground">{toShare}</b> kept photo{toShare === 1 ? '' : 's'} in this view will become findable by
			anyone with the event's share link (by selfie or jersey number).
		</p>
	{:else}
		<p>
			<b class="text-foreground">{toJpeg}</b> undecided photo{toJpeg === 1 ? '' : 's'} in this view will be marked JPEG
			only. Their RAW files move to the trash the next time you apply.
		</p>
	{/if}
</ConfirmDialog>
