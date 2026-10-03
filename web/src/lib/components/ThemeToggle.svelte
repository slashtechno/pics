<script lang="ts">
	import Monitor from '@lucide/svelte/icons/monitor';
	import Moon from '@lucide/svelte/icons/moon';
	import Sun from '@lucide/svelte/icons/sun';
	import { Button } from '$lib/components/ui/button';
	import * as DropdownMenu from '$lib/components/ui/dropdown-menu';
	import { theme, type ThemePref } from '$lib/theme.svelte';
</script>

<DropdownMenu.Root>
	<DropdownMenu.Trigger>
		{#snippet child({ props })}
			<Button {...props} variant="ghost" size="icon" aria-label="Theme">
				{#if theme.resolved === 'dark'}<Moon />{:else}<Sun />{/if}
			</Button>
		{/snippet}
	</DropdownMenu.Trigger>
	<DropdownMenu.Content align="end">
		<DropdownMenu.RadioGroup value={theme.pref} onValueChange={(v) => theme.set(v as ThemePref)}>
			<DropdownMenu.RadioItem value="system"><Monitor /> System</DropdownMenu.RadioItem>
			<DropdownMenu.RadioItem value="light"><Sun /> Light</DropdownMenu.RadioItem>
			<DropdownMenu.RadioItem value="dark"><Moon /> Dark</DropdownMenu.RadioItem>
		</DropdownMenu.RadioGroup>
	</DropdownMenu.Content>
</DropdownMenu.Root>
