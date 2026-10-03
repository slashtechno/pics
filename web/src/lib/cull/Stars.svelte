<script lang="ts">
	let { rating }: { rating: number } = $props();
</script>

{#if rating > 0}
	<span class="stars" aria-label="{rating} stars">{'★'.repeat(rating)}<span class="off">{'★'.repeat(5 - rating)}</span></span>
{/if}

<style>
	.stars {
		color: #f2b01e;
		letter-spacing: -1px;
		font-size: 0.8rem;
	}
	.off {
		opacity: 0.25;
	}
</style>
