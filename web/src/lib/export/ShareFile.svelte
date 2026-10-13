<script lang="ts">
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import Send from '@lucide/svelte/icons/send';
	import Share2 from '@lucide/svelte/icons/share-2';
	import { errorMessage } from '$lib/api/client';
	import { Button } from '$lib/components/ui/button';
	import { notify } from '$lib/toast';

	/** `load` fetches the file; `key` changes when it would be a different file, which drops a prepared one. */
	let {
		load,
		name,
		key,
		ondone
	}: { load: () => Promise<Blob>; name: string; key: unknown; ondone?: () => void } = $props();

	// Two taps on purpose: Safari drops the user gesture if the share call comes after a slow download.
	let state = $state<'idle' | 'preparing' | 'ready'>('idle');
	let file: File | null = null;

	$effect(() => {
		void key;
		state = 'idle';
		file = null;
	});

	async function prepare() {
		state = 'preparing';
		const forKey = key;
		try {
			const blob = await load();
			if (forKey !== key) return;
			file = new File([blob], name, { type: blob.type });
			state = 'ready';
		} catch (e) {
			state = 'idle';
			notify('error', errorMessage(e));
		}
	}

	async function send() {
		if (!file) return;
		let sent = false;
		try {
			await navigator.share({ files: [file] });
			sent = true;
		} catch (e) {
			// Backing out of the share sheet is not an error, and not a reason to close the dialog behind it.
			if (!(e instanceof DOMException && e.name === 'AbortError')) notify('error', errorMessage(e));
		}
		state = 'idle';
		file = null;
		if (sent) ondone?.();
	}
</script>

{#if state === 'ready'}
	<Button variant="outline" onclick={send}><Send />Send</Button>
{:else if state === 'preparing'}
	<Button variant="outline" disabled><LoaderCircle class="animate-spin" />Preparing…</Button>
{:else}
	<Button variant="outline" onclick={prepare}><Share2 />Share…</Button>
{/if}
