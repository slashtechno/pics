<script lang="ts">
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { errorMessage } from '$lib/api/client';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { plural } from '$lib/format';
	import { fileOps } from '$lib/trash/ops.svelte';
	import { notify } from '$lib/toast';
	import { deleteEvent, type EventOut } from './api';

	let { event }: { event: EventOut } = $props();
	let open = $state(false);
	let typed = $state('');
	const matches = $derived(typed.trim() === event.name);

	async function del() {
		try {
			await fileOps.start(() => deleteEvent(event.id, event.name));
			open = false;
			typed = '';
		} catch (e) {
			notify('error', errorMessage(e));
		}
	}
</script>

<Button
	variant="ghost"
	size="icon"
	title="Delete this gallery"
	aria-label="Delete this gallery"
	disabled={fileOps.busy}
	onclick={() => (open = true)}
>
	<Trash2 class="size-4 text-muted-foreground hover:text-destructive" />
</Button>

<ConfirmDialog
	bind:open
	title={`Delete “${event.name}”?`}
	confirmLabel="Delete gallery"
	busyLabel="Deleting…"
	destructive
	busy={fileOps.busy}
	confirmDisabled={!matches}
	onconfirm={del}
>
	<p>
		The event's {plural(event.photo_count, 'photo')} leave the NAS: their files move to the trash and the gallery
		is hidden, and its guest links stop working. Until the trash empties you can bring it back with
		<b class="text-foreground">Restore</b> on the Events page. After that it is gone for good.
	</p>
	<p>Type the event's name to confirm:</p>
	<Input bind:value={typed} placeholder={event.name} />
</ConfirmDialog>
