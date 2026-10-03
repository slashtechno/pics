<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import Send from '@lucide/svelte/icons/send';
	import Share2 from '@lucide/svelte/icons/share-2';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { errorMessage } from '$lib/api/client';
	import { notify } from '$lib/toast';
	import { fetchPhotoExport, photoExportUrl, type ExportTarget } from './api';

	let { id, stem }: { id: number; stem: string } = $props();

	const TARGETS: { target: ExportTarget; label: string }[] = [
		{ target: 'instagram', label: 'Instagram (2048 px)' },
		{ target: 'full', label: 'Google Photos (full quality)' }
	];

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
					<span class="max-sm:sr-only">{canShareFiles ? 'Share…' : 'Export…'}</span>
				</Button>
			{/snippet}
		</DropdownMenu.Trigger>
		<DropdownMenu.Content align="end">
			{#each TARGETS as t (t.target)}
				<DropdownMenu.Item onSelect={() => prepare(t.target)}>{t.label}</DropdownMenu.Item>
			{/each}
		</DropdownMenu.Content>
	</DropdownMenu.Root>
{/if}
