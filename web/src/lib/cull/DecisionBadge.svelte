<script lang="ts">
	import Pill from '$lib/components/Pill.svelte';
	import type { Decision } from './api';
	import { DECISIONS } from './labels';

	let { decision, full = false, overlay = false }: { decision: Decision; full?: boolean; overlay?: boolean } = $props();
	const d = $derived(DECISIONS[decision]);
</script>

<Pill dot={d.dot} {overlay}>{full ? d.label : d.short}</Pill>
