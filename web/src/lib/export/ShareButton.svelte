<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import Send from '@lucide/svelte/icons/send';
	import Share2 from '@lucide/svelte/icons/share-2';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { errorMessage } from '$lib/api/client';
	import { originalUrl } from '$lib/cull/api';
	import { guard } from '$lib/guard.svelte';
	import { notify } from '$lib/toast';
	import { fetchPhotoExport, photoExportUrl, type ExportTarget } from './api';

	/** `files` are the photo's files that can still be downloaded as they are. */
	let { id, stem, files }: { id: number; stem: string; files: { id: number; kind: string }[] } = $props();

	// The camera JPEG is already a "full quality" download; the exported copy is only needed to get a JPEG out of a RAW-only photo.
	const hasJpeg = $derived(files.some((f) => f.kind === 'jpeg'));
	const original = guard(); // a full-size original is the biggest thing this screen can ask for

	// Phones (over https) can hand a file to another app. Everywhere else the JPEG just downloads.
	const canShareFiles =
		typeof navigator !== 'undefined' &&
		typeof navigator.canShare === 'function' &&
		navigator.canShare({ files: [new File([''], 'a.jpg', { type: 'image/jpeg' })] });

	// Two taps on purpose: Safari drops the user gesture if the share call comes after a slow download.
	let state = $state<'idle' | 'preparing' | 'ready'>('idle');
	let file: File | null = null;

	$effect(() => {
		void id;
		state = 'idle';
		file = null;
	});

	function download(target: ExportTarget) {
		const a = document.createElement('a');
		a.href = photoExportUrl(id, target);
		a.download = '';
		a.click();
	}

	async function prepare(target: ExportTarget) {
		if (!canShareFiles) return download(target);
		state = 'preparing';
		const forId = id;
		try {
			const blob = await fetchPhotoExport(id, target);
			if (forId !== id) return;
			file = new File([blob], `${stem}-${target}.jpg`, { type: 'image/jpeg' });
			state = 'ready';
		} catch (e) {
			state = 'idle';
			notify('error', errorMessage(e));
		}
	}

	async function send() {
		if (!file) return;
		try {
			await navigator.share({ files: [file], title: stem });
		} catch (e) {
			if (!(e instanceof DOMException && e.name === 'AbortError')) notify('error', errorMessage(e));
		}
		state = 'idle';
		file = null;
	}
</script>

{#if state === 'ready'}
	<Button size="sm" onclick={send}><Send />Send</Button>
{:else if state === 'preparing'}
	<Button size="sm" variant="ghost" disabled><LoaderCircle class="animate-spin" />Preparing…</Button>
{:else}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger>
			{#snippet child({ props })}
				<Button {...props} size="sm" variant="ghost">
					{#if canShareFiles}<Share2 />{:else}<Download />{/if}
					<span class="max-lg:sr-only">{canShareFiles ? 'Share…' : 'Download'}</span>
				</Button>
			{/snippet}
		</DropdownMenu.Trigger>
		<DropdownMenu.Content align="end">
			<DropdownMenu.Item onSelect={() => prepare('small')}>Small (2400 px, modified)</DropdownMenu.Item>
			{#if !hasJpeg}
				<DropdownMenu.Item onSelect={() => prepare('full')}>JPEG from the RAW (untouched)</DropdownMenu.Item>
			{/if}
			{#each files as f (f.id)}
				<DropdownMenu.Item>
					{#snippet child({ props })}
						<a
							{...props}
							href={originalUrl(id, f.kind as 'jpeg' | 'raw')}
							download
							onclick={(e) => !original.press() && e.preventDefault()}
							>{f.kind === 'raw' ? 'RAW' : 'JPEG'} original</a
						>
					{/snippet}
				</DropdownMenu.Item>
			{/each}
		</DropdownMenu.Content>
	</DropdownMenu.Root>
{/if}
