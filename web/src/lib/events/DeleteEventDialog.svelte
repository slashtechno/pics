<script lang="ts">
	import Trash2 from '@lucide/svelte/icons/trash-2';
	import { errorMessage } from '$lib/api/client';
	import ConfirmDialog from '$lib/components/ConfirmDialog.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';
	import { plural } from '$lib/format';
	import { notify } from '$lib/toast';
	import { deleteEvent, type EventOut } from './api';

	let { event, ondeleted }: { event: EventOut; ondeleted: () => void } = $props();
	let open = $state(false);
	let typed = $state('');
	let busy = $state(false);
	const matches = $derived(typed.trim() === event.name);

	async function del() {
		busy = true;
		try {
			const r = await deleteEvent(event.id, event.name);
			open = false;
			typed = '';
			if (r.left > 0) notify('warn', `${r.left} files couldn't be moved; the gallery stays — try again`, r.errors[0]);
			else if (r.errors.length) notify('warn', `“${event.name}” is hidden; ${r.errors.length} files couldn't move — fix and try again`, r.errors[0]);
			else notify('success', `“${event.name}” deleted. Its files wait in the trash; undo with Restore until the trash empties.`);
			ondeleted();
		} catch (e) {
			notify('error', errorMessage(e));
		} finally {
			busy = false;
		}
	}
</script>

<Button
	variant="ghost"
	size="icon"
	title="Delete this gallery"
	aria-label="Delete this gallery"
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
	{busy}
	confirmDisabled={!matches}
	onconfirm={del}
>
	<p>
		The event's {plural(event.photo_count, 'photo')} are removed from the NAS
		<b class="text-foreground">for good</b> (moved to the trash, then deleted at once — the trash's grace
		period doesn't protect them). Guests' links die with the event.
	</p>
	<p>This can't be undone. Type the event's name to confirm:</p>
	<Input bind:value={typed} placeholder={event.name} onkeydown={(e) => e.key === 'Enter' && matches && del()} />
</ConfirmDialog>
