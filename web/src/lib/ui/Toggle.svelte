<script lang="ts">
	let {
		checked = $bindable(false),
		label,
		hint,
		disabled = false,
		onchange
	}: { checked?: boolean; label: string; hint?: string; disabled?: boolean; onchange?: (checked: boolean) => void } =
		$props();
</script>

<label class="toggle">
	<input type="checkbox" role="switch" bind:checked {disabled} onchange={() => onchange?.(checked)} />
	<span class="track"><span class="thumb"></span></span>
	<span class="text">{label}{#if hint}<span class="hint">{hint}</span>{/if}</span>
</label>

<style>
	.text {
		display: grid;
	}
	.hint {
		color: var(--muted);
		font-size: var(--text-sm);
	}
	.toggle {
		display: inline-flex;
		align-items: center;
		gap: var(--space-2);
		cursor: pointer;
		user-select: none;
	}
	input {
		position: absolute;
		opacity: 0;
		pointer-events: none;
	}
	.track {
		width: 36px;
		height: 20px;
		border-radius: 999px;
		background: var(--border);
		position: relative;
		transition: background 0.15s;
		flex: none;
	}
	.thumb {
		position: absolute;
		top: 2px;
		left: 2px;
		width: 16px;
		height: 16px;
		border-radius: 50%;
		background: #fff;
		transition: transform 0.15s;
	}
	input:checked + .track {
		background: var(--accent);
	}
	input:checked + .track .thumb {
		transform: translateX(16px);
	}
	input:focus-visible + .track {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}
	input:disabled + .track {
		opacity: 0.5;
	}
</style>
