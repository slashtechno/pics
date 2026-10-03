<script lang="ts">
	import Aperture from '@lucide/svelte/icons/aperture';
	import { APP_NAME } from '$lib/app';
	import { cn } from '$lib/utils';

	let { class: className }: { class?: string } = $props();
</script>

<span class={cn('inline-flex items-center gap-2 font-semibold tracking-tight', className)}>
	<Aperture class="size-5 text-primary" />{APP_NAME}
</span>
