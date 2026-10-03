<script lang="ts">
	import FormField from '$lib/components/FormField.svelte';
	import { Button } from '$lib/components/ui/button';
	import { Input } from '$lib/components/ui/input';

	let { busy, onsearch }: { busy: boolean; onsearch: (number: string) => void } = $props();
	let number = $state('');
</script>

<form
	class="flex items-end gap-2"
	onsubmit={(e) => {
		e.preventDefault();
		if (number.trim()) onsearch(number.trim());
	}}
>
	<div class="flex-1">
		<FormField label="Jersey or bib number">
			<Input bind:value={number} inputmode="numeric" pattern="[0-9]*" maxlength={3} placeholder="23" />
		</FormField>
	</div>
	<Button type="submit" variant="outline" disabled={busy || !number.trim()}>Find</Button>
</form>
