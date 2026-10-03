<script lang="ts">
	import { time } from '$lib/format';
	import Button from '$lib/ui/Button.svelte';
	import type { Decision } from './api';
	import { largeUrl, originalUrl, thumbUrl } from './api';
	import type { Cull } from './cull.svelte';
	import { DECISIONS, hasJpeg, isInTrash, refusal } from './labels';
	import PhotoBadges from './PhotoBadges.svelte';

	let { cull }: { cull: Cull } = $props();
	const p = $derived(cull.current!);
	const COMPARE = 4;

	// Up to four burst frames around the current one, so neighbours are always in view
	const compare = $derived.by(() => {
		if (cull.burst.length < 2) return [];
		const i = cull.burst.findIndex((f) => f.id === p.id);
		const start = Math.max(0, Math.min(i - 1, cull.burst.length - COMPARE));
		return cull.burst.slice(start, start + COMPARE);
	});
	const downloads = $derived(p.files.filter((f) => f.state === 'present' || f.state === 'trashed'));
	let zoomFailed = $state(false);
	$effect(() => {
		void p.id;
		zoomFailed = false;
	});

	let strip = $state<HTMLElement>();
	$effect(() => {
		void p.id;
		strip?.querySelector('[aria-current="true"]')?.scrollIntoView({ inline: 'center', block: 'nearest' });
	});
</script>

<div class="loupe" role="dialog" aria-label="Photo viewer">
	<header>
		<div class="title">
			<strong>{p.stem}</strong>
			<span class="dim">{time(p.captured_at)} · {p.camera}</span>
			<PhotoBadges photo={p} full />
			{#if isInTrash(p)}<span class="dim">In trash: restore by changing its decision and applying</span>{/if}
		</div>
		<div class="actions">
			{#each Object.entries(DECISIONS) as [value, d] (value)}
				<button
					class="decide"
					style:--c={d.color}
					class:on={p.decision === value}
					disabled={refusal(p, value as Decision) !== null}
					onclick={() => cull.decide(value as Decision)}
					title="{d.label} ({d.key})">{d.short} <kbd>{d.key}</kbd></button
				>
			{/each}
			{#each downloads as f (f.id)}
				<Button size="sm" variant="ghost" href={originalUrl(p.id, f.kind as 'jpeg' | 'raw')} download>
					⤓ {f.kind === 'raw' ? 'RAW' : 'JPEG'}
				</Button>
			{/each}
			<Button size="sm" variant="ghost" onclick={() => (cull.zoom = !cull.zoom)}>{cull.zoom ? 'Fit' : 'Zoom 100%'} <kbd>Z</kbd></Button>
			<Button size="sm" variant="ghost" onclick={() => ((cull.loupe = false), (cull.zoom = false))}>Close <kbd>Esc</kbd></Button>
		</div>
	</header>

	<div class="stage">
		{#if cull.zoom && !zoomFailed && hasJpeg(p)}
			<div class="zoom">
				<img src={originalUrl(p.id, 'jpeg')} alt={p.stem} onerror={() => ((zoomFailed = true), cull.say('info', 'No JPEG on the NAS yet; showing the preview'))} />
			</div>
		{:else if compare.length && !cull.zoom}
			<div class="compare" style:--n={compare.length}>
				{#each compare as f (f.id)}
					<button class="frame" class:current={f.id === p.id} onclick={() => (cull.cursor = f.id)}>
						<img src={largeUrl(f.id)} alt={f.stem} class:rejected={f.decision === 'reject'} />
						<span class="caption">
							{cull.burst.indexOf(f) + 1}/{cull.burst.length}
							{#if f.burst_best}<b>· sharpest</b>{/if}
							· {DECISIONS[f.decision].short}
						</span>
					</button>
				{/each}
			</div>
		{:else}
			<img class="single" src={largeUrl(p.id)} alt={p.stem} />
		{/if}
	</div>

	<div class="strip" bind:this={strip}>
		{#each cull.order as id (id)}
			<button aria-current={id === p.id} onclick={() => (cull.cursor = id)}>
				<img src={thumbUrl(id)} alt="" loading="lazy" />
			</button>
		{/each}
	</div>
</div>

<style>
	/* Always dark: photos are judged against a neutral dark surround */
	.loupe {
		position: fixed;
		inset: 0;
		z-index: 50;
		background: #0d0d0c;
		color: #ecebe7;
		display: grid;
		grid-template-rows: auto 1fr auto;
	}
	header {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		gap: var(--space-2);
		padding: var(--space-2) var(--space-4);
		background: #181817;
	}
	header :global(.btn.ghost) {
		color: #ecebe7;
	}
	header :global(.btn.ghost:hover) {
		background: #2a2a28;
	}
	.title,
	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
	}
	.dim {
		color: #9d9a92;
		font-size: var(--text-sm);
	}
	kbd {
		background: transparent;
		color: inherit;
		border-color: #555;
		font-size: 0.7rem;
	}
	.decide {
		border: 1px solid var(--c);
		background: transparent;
		color: #ecebe7;
		border-radius: var(--radius);
		padding: 3px 8px;
		cursor: pointer;
		font-size: var(--text-sm);
	}
	.decide.on {
		background: var(--c);
		color: #fff;
	}
	.decide:disabled {
		opacity: 0.3;
		cursor: not-allowed;
	}
	.stage {
		min-height: 0;
		display: grid;
		place-items: center;
		padding: var(--space-3);
	}
	.single {
		max-width: 100%;
		max-height: 100%;
		object-fit: contain;
	}
	.zoom {
		width: 100%;
		height: 100%;
		overflow: auto;
	}
	.zoom img {
		display: block;
		margin: auto;
	}
	.compare {
		display: grid;
		grid-template-columns: repeat(var(--n), 1fr);
		gap: var(--space-2);
		width: 100%;
		height: 100%;
	}
	.frame {
		display: grid;
		grid-template-rows: 1fr auto;
		min-height: 0;
		background: none;
		border: 2px solid transparent;
		border-radius: var(--radius);
		padding: var(--space-1);
		color: inherit;
		cursor: pointer;
	}
	.frame.current {
		border-color: var(--accent);
	}
	.frame img {
		width: 100%;
		height: 100%;
		object-fit: contain;
		min-height: 0;
	}
	.rejected {
		opacity: 0.35;
	}
	.caption {
		font-size: var(--text-sm);
		color: #b9b6ae;
		padding-top: var(--space-1);
	}
	.strip {
		display: flex;
		gap: 4px;
		overflow-x: auto;
		padding: var(--space-2);
		background: #181817;
	}
	.strip button {
		flex: none;
		padding: 0;
		border: 2px solid transparent;
		border-radius: 4px;
		background: none;
		cursor: pointer;
	}
	.strip button[aria-current='true'] {
		border-color: var(--accent);
	}
	.strip img {
		height: 56px;
		display: block;
	}
</style>
