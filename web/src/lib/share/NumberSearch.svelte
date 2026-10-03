<script lang="ts">
	import Button from '$lib/ui/Button.svelte';
	import Field from '$lib/ui/Field.svelte';

	let { busy, onsearch }: { busy: boolean; onsearch: (number: string) => void } = $props();
	let number = $state('');
</script>

<form
	onsubmit={(e) => {
		e.preventDefault();
		if (number.trim()) onsearch(number.trim());
	}}
>
	<Field label="Jersey or bib number">
		<input bind:value={number} inputmode="numeric" pattern="[0-9]*" maxlength="3" placeholder="23" />
	</Field>
	<Button type="submit" disabled={busy || !number.trim()}>Find</Button>
</form>

<style>
	form {
		display: grid;
		grid-template-columns: 1fr auto;
		gap: var(--space-2);
		align-items: end;
	}
</style>
