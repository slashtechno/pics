<script lang="ts">
	import { profile, type ProfileOut } from './api';

	/** The owner's profile links, at the foot of every page a guest sees. Optional: without any there is no footer. */
	let who = $state<ProfileOut | null>(null);

	$effect(() => {
		profile().then((a) => (who = a), () => {});
	});
</script>

{#if who?.links.length}
	<footer class="flex flex-wrap items-center justify-center gap-x-5 gap-y-1 border-t border-border/50 px-4 pb-10 pt-8 text-sm text-muted-foreground">
		{#each who.links as link (link.text)}
			{#if link.url}
				<a href={link.url} rel="noopener" class="hover:text-foreground hover:underline">{link.text}</a>
			{:else}
				<span>{link.text}</span>
			{/if}
		{/each}
	</footer>
{/if}
