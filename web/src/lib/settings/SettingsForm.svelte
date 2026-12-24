<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import { Button } from '$lib/components/ui/button';
	import FormField from '$lib/components/FormField.svelte';
	import * as Card from '$lib/components/ui/card';
	import { Input } from '$lib/components/ui/input';
	import { Switch } from '$lib/components/ui/switch';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import Plus from '@lucide/svelte/icons/plus';
	import X from '@lucide/svelte/icons/x';
	import { notify } from '$lib/toast';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { resetSettings, saveSettings, type RuntimeSettings } from './api';

	let { value = $bindable(), onsaved }: { value: RuntimeSettings; /** Called with what the server now has, after a save or a reset. */ onsaved: (server: RuntimeSettings) => void } = $props();
	let busy = $state(false);
	const MAX_LINKS = 4; // the watermark stacks them; the server refuses more

	/** The order is the watermark's line order and the footer's: move a link one place up or down. */
	function move(i: number, by: -1 | 1) {
		const [link] = value.links.splice(i, 1);
		value.links.splice(i + by, 0, link);
	}

	let resetting = $state(false);

	async function reset() {
		busy = true;
		try {
			value = await resetSettings();
			onsaved(value);
			resetting = false;
			notify('success', "Back to the hub's config.");
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
		}
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		try {
			value = await saveSettings(value);
			onsaved(value);
			notify('success', 'Settings saved.');
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
		}
	}
</script>

<Card.Root>
	<Card.Header>
		<Card.Title>Settings</Card.Title>
		<Card.Description>
			Saving takes over all of them from the hub's config (the file or environment): from then on they live in the
			hub's database and the config no longer controls them. Losing the database reverts to the config.
			Passwords, URLs, alert webhooks and security behaviour stay in the config for good.
		</Card.Description>
	</Card.Header>
	<Card.Content>
		<form class="grid gap-4" onsubmit={save}>
			<div class="grid gap-4 sm:grid-cols-2">
				<FormField
					label="Artist"
					hint="Written to the EXIF Artist and © tags of guest downloads, and of exports that are reduced or watermarked."
				>
					<Input bind:value={value.artist} placeholder="Your name" maxlength={80} />
				</FormField>
				<FormField
					label="Days in the trash"
					hint="Culled files are deleted for good after this many days. 0 keeps them until you press Empty trash."
				>
					<Input type="number" min={0} max={365} required bind:value={value.trash_days} />
				</FormField>
				<FormField label="Database snapshots kept" hint="One a day, in the data folder. 0 turns them off.">
					<Input type="number" min={0} max={90} required bind:value={value.backups_keep} />
				</FormField>
			</div>
			<fieldset class="grid gap-2">
				<legend class="mb-1.5 text-sm leading-none font-medium">Profile links</legend>
				{#each value.links as link, i (i)}
					<div class="flex items-center gap-2">
						<Input bind:value={link.text} placeholder="@you" required maxlength={40} aria-label="Link text" />
						<Input bind:value={link.url} placeholder="https://instagram.com/you" maxlength={200} aria-label="Link address" />
						<Switch bind:checked={link.watermark} aria-label="On the watermark" />
						<Button variant="ghost" size="icon" aria-label="Move up" disabled={i === 0} onclick={() => move(i, -1)}><ArrowUp /></Button>
						<Button variant="ghost" size="icon" aria-label="Move down" disabled={i === value.links.length - 1} onclick={() => move(i, 1)}><ArrowDown /></Button>
						<Button variant="ghost" size="icon" aria-label="Remove link" onclick={() => value.links.splice(i, 1)}><X /></Button>
					</div>
				{/each}
				{#if value.links.length < MAX_LINKS}
					<div>
						<Button variant="outline" size="sm" onclick={() => value.links.push({ text: '', url: '', watermark: true })}>
							<Plus />Add link
						</Button>
					</div>
				{/if}
				<p class="text-xs text-muted-foreground">
					Your website, Instagram, anything, in the order the watermark stacks them. The text is what the watermark says and the home page shows; the address (https://…) is where the home page links, or empty for plain text. The switch puts it on watermarked photos.
				</p>
			</fieldset>
			<div class="flex gap-2">
				<Button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save'}</Button>
				<Button variant="outline" disabled={busy} onclick={() => (resetting = true)}>Use the config again</Button>
			</div>
		</form>
	</Card.Content>
</Card.Root>

<ConfirmDialog bind:open={resetting} title="Use the hub's config again?" confirmLabel="Reset" destructive {busy} onconfirm={reset}>
	<p>Every value on this page goes back to what the hub's config says, and your saved changes are forgotten.</p>
</ConfirmDialog>