<script lang="ts">
	import Dices from '@lucide/svelte/icons/dices';
	import X from '@lucide/svelte/icons/x';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import type { EventOut, EventPatch } from './api';

	/** The event's link name, its random-address button and the older links (aliases) that still work. */
	let {
		event,
		save,
		onrandom
	}: {
		event: EventOut;
		save: (patch: Partial<EventPatch>) => Promise<boolean>;
		onrandom: () => void;
	} = $props();

	let editAddress = $state('');
	let newAlias = $state('');
	const aliasList = $derived(event.aliases.split(',').filter(Boolean));
	/** A name the owner typed is a link; a random address isn't, and shouldn't be read as one. */
	const named = $derived(/^[a-z0-9][a-z0-9-]*$/.test(event.address));

	$effect(() => {
		editAddress = event.address;
	});

	async function addAlias() {
		const alias = newAlias.trim().toLowerCase();
		if (!alias) return;
		if (await save({ aliases: [...aliasList, alias].join(',') })) newAlias = '';
	}

	let confirming = $state(false);
	let revoking = $state(''); // the alias the dialog is about
	let busy = $state(false);
	async function revoke() {
		busy = true;
		if (await save({ aliases: aliasList.filter((a) => a !== revoking).join(',') })) confirming = false;
		busy = false;
	}
</script>

<div class="grid gap-2">
	<div class="flex items-center gap-1.5">
		<span class="font-mono text-xs text-muted-foreground">/e/</span>
		<Input
			bind:value={editAddress}
			placeholder="championship-2026"
			aria-label="Event link"
			class="font-mono text-xs"
			title="The event's one link: /e/<this>. Type a name, or press the button for a random one."
			onchange={() => save({ address: editAddress })}
		/>
		<Button
			variant="outline"
			size="sm"
			title="Replace it with a fresh random link; the old one keeps working as an alias"
			onclick={onrandom}
		><Dices />Random</Button>
	</div>
	<p class="text-xs text-muted-foreground">
		{#if named}
			The <em>only</em> address guests use, and what the home page links to. Type a name to
			change it — an address you already handed out keeps working below.
		{:else}
			A random address: unguessable, and nobody can type it. Give it a name if you want one
			they can say out loud — the random one keeps working as an alias.
		{/if}
	</p>
	<div class="flex flex-wrap items-center gap-1.5">
		{#each aliasList as a (a)}
			<button
				type="button"
				class="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs text-muted-foreground hover:border-destructive/50 hover:text-foreground"
				title="Revoke this link"
				aria-label="Revoke the link /e/{a}"
				onclick={() => ((revoking = a), (confirming = true))}
			>{a}<X class="size-3" /></button>
		{/each}
		<Input
			bind:value={newAlias}
			placeholder="an older link of this event…"
			aria-label="Add an older link that keeps working"
			class="h-7 w-40 font-mono text-xs"
			onchange={addAlias}
		/>
	</div>
	{#if aliasList.length}
		<p class="text-xs text-muted-foreground">
			These keep working too. Remove one to revoke that link.
		</p>
	{/if}
</div>

<ConfirmDialog
	bind:open={confirming}
	title="Stop /e/{revoking} working?"
	confirmLabel="Revoke link"
	destructive
	{busy}
	onconfirm={revoke}
>
	<p>The link and any printed QR code of it stop opening this event. A random link can't be brought back.</p>
</ConfirmDialog>
