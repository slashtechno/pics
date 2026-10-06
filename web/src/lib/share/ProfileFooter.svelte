<script lang="ts">
	import { profile, type ProfileOut } from './api';

	/** The owner's website and Instagram, at the foot of every page a guest sees. Optional: without a profile there is no footer. */
	let who = $state<ProfileOut | null>(null);

	$effect(() => {
		profile().then((a) => (who = a), () => {});
	});
</script>

{#if who?.website || who?.instagram}
	<footer class="flex items-center justify-center gap-5 border-t border-border/50 px-4 pb-10 pt-8 text-sm text-muted-foreground">
		{#if who?.website}
			<a href={who.website.url} rel="noopener" class="hover:text-foreground hover:underline">{who.website.display}</a>
		{/if}
		{#if who?.instagram}
			<a href={who.instagram.url} rel="noopener" class="hover:text-foreground hover:underline">{who.instagram.display}</a>
		{/if}
	</footer>
{/if}
