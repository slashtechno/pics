<script lang="ts">
	import { errorMessage } from '$lib/api/client';
	import { Button } from '$lib/components/ui/button';
	import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '$lib/components/ui/card';
	import FormField from '$lib/components/FormField.svelte';
	import { Input } from '$lib/components/ui/input';
	import { plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import { saveSettings, type RuntimeSettings } from './api';

	let { value = $bindable() }: { value: RuntimeSettings } = $props();
	let busy = $state(false);

	async function save() {
		busy = true;
		try {
			value = await saveSettings(value);
			notify('success', 'Settings saved.');
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
		}
	}
</script>

<Card>
	<CardHeader>
		<CardTitle>Settings</CardTitle>
		<CardDescription>
			Saving takes over all four from the hub's config (the file or environment): from then on they live in the
			hub's database and the config no longer controls them. Losing the database reverts to the config.
			Passwords, URLs, alert webhooks and security behaviour stay in the config for good.
		</CardDescription>
	</CardHeader>
	<CardContent class="grid gap-4">
		<div class="grid gap-4 sm:grid-cols-2">
			<FormField label="Website" hint="Watermarked on downloads as `example.com`, and linked from the home page.">
				<Input bind:value={value.website} placeholder="example.com" maxlength={120} />
			</FormField>
			<FormField label="Instagram" hint="Watermarked as `@you`, and linked from the home page. The @ is added for you.">
				<Input bind:value={value.instagram} placeholder="you" maxlength={120} />
			</FormField>
			<FormField
				label="Artist"
				hint="Becomes the EXIF Artist + © tags of guest downloads and Instagram exports."
			>
				<Input bind:value={value.artist} placeholder="Your name" maxlength={80} />
			</FormField>
			<FormField
				label="Days in the trash"
				hint={`Culled files are deleted for good after ${plural(value.trash_days, 'day')}. 0 keeps them until you press Empty trash.`}
			>
				<Input type="number" min={0} max={365} bind:value={value.trash_days} />
			</FormField>
			<FormField label="Database snapshots kept" hint="One a day, in the data folder. 0 turns them off.">
				<Input type="number" min={0} max={90} bind:value={value.backups_keep} />
			</FormField>
		</div>
		<div><Button disabled={busy} onclick={save}>{busy ? 'Saving…' : 'Save'}</Button></div>
	</CardContent>
</Card>