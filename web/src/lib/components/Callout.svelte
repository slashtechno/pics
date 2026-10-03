<script lang="ts">
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import Info from '@lucide/svelte/icons/info';
	import OctagonX from '@lucide/svelte/icons/octagon-x';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import X from '@lucide/svelte/icons/x';
	import type { Snippet } from 'svelte';
	import { appear } from '$lib/motion';
	import type { Tone } from '$lib/toast';
	import * as Alert from '$lib/components/ui/alert';
	import { Button } from '$lib/components/ui/button';
	import { cn } from '$lib/utils';

	// For messages that must stay on screen (errors, warnings, results). Passing news goes through notify().
	let {
		tone = 'info',
		title,
		children,
		ondismiss
	}: { tone?: Tone; title?: string; children: Snippet; ondismiss?: () => void } = $props();

	const looks = {
		info: { icon: Info, color: 'text-primary' },
		success: { icon: CircleCheck, color: 'text-d-keep-both' },
		warn: { icon: TriangleAlert, color: 'text-shared' },
		error: { icon: OctagonX, color: 'text-destructive' }
	};
	const Icon = $derived(looks[tone].icon);
</script>

<div in:appear>
	<Alert.Root role={tone === 'error' ? 'alert' : 'status'} class={cn(ondismiss && 'pr-10')}>
		<Icon class={looks[tone].color} />
		{#if title}<Alert.Title>{title}</Alert.Title>{/if}
		<Alert.Description class="text-foreground/90">{@render children()}</Alert.Description>
		{#if ondismiss}
			<Button variant="ghost" size="icon-xs" class="absolute top-1.5 right-1.5" aria-label="Dismiss" onclick={ondismiss}>
				<X />
			</Button>
		{/if}
	</Alert.Root>
</div>
