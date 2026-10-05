<script lang="ts">
	import Keyboard from '@lucide/svelte/icons/keyboard';
	import ListChecks from '@lucide/svelte/icons/list-checks';
	import SquareCheckBig from '@lucide/svelte/icons/square-check-big';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import Kbd from '$lib/components/Kbd.svelte';
	import SegmentedControl from '$lib/components/SegmentedControl.svelte';
	import SettingSwitch from '$lib/components/SettingSwitch.svelte';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { plural } from '$lib/format';
	import { SORTS } from '$lib/sort';
	import type { Cull } from './cull.svelte';
	import FilterMenu from './FilterMenu.svelte';

	let { cull, onhelp }: { cull: Cull; onhelp: () => void } = $props();

	// Bulk actions act on the photos the current filter shows; the dialog states the exact count first.
	type Bulk = 'jpeg' | 'share';
	let confirming = $state<Bulk>('jpeg');
	let open = $state(false);
	const toJpeg = $derived(cull.jpegCandidates.length);
	const toShare = $derived(cull.shareCandidates.length);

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
		<SettingSwitch compact bind:checked={cull.autoAdvance}>
			{#snippet label()}Advance<span class="max-sm:hidden"> after deciding</span>{/snippet}
		</SettingSwitch>
		<SegmentedControl compact label="Sort order" options={SORTS} value={cull.sort} onchange={(s) => cull.setSort(s)} />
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
			<b class="text-foreground">{plural(toShare, 'kept photo')}</b> in this view will become findable by
			anyone with the event's share link (by selfie or jersey number).
		</p>
	{:else}
		<p>
			<b class="text-foreground">{plural(toJpeg, 'undecided photo')}</b> in this view will be marked JPEG
			only. Their RAW files move to the trash the next time you apply.
		</p>
	{/if}
</ConfirmDialog>
