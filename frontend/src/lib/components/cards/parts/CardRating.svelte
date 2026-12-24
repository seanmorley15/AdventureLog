<script lang="ts">
	import { t } from 'svelte-i18n';
	import Star from '~icons/mdi/star';

	interface Props {
		/** 0–5. Renders nothing when empty. */
		rating?: number | null;
		/** When it is an average of rated visits, how many: shown as "4.3 · 3 visits". */
		visitCount?: number;
	}

	let { rating = null, visitCount = 0 }: Props = $props();
</script>

{#if rating}
	<span class="inline-flex items-center gap-1 text-sm" aria-label={`${rating}/5`}>
		<Star class="h-4 w-4 text-warning" />
		<span class="font-medium">{rating}</span>
		{#if visitCount > 0}
			<span class="text-base-content/70"
				>· {$t('visits.rated_visits', { values: { count: visitCount } })}</span
			>
		{:else}
			<span class="-ml-0.5 text-base-content/70">/5</span>
		{/if}
	</span>
{/if}
