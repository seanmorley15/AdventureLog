<!-- The progress section of the World Travel filter panels: a bar, and how many are visited. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import Trophy from '~icons/mdi/trophy';

	interface Props {
		visited: number;
		total: number;
		/** Said once everything is visited, e.g. "Country completed". */
		completed?: string;
	}

	let { visited, total, completed }: Props = $props();

	const percent = $derived(total > 0 ? Math.round((visited / total) * 100) : 0);
</script>

<FilterSection title={$t('worldtravel.progress')} icon={Trophy}>
	<progress
		class="progress progress-primary w-full"
		value={visited}
		max={total || 1}
		aria-label={$t('worldtravel.progress')}
	></progress>
	<p class="flex justify-between text-sm">
		<span>{visited} {$t('worldtravel.of')} {total}</span>
		<span class="font-semibold">{percent}%</span>
	</p>
	{#if completed && total > 0 && visited >= total}
		<p class="text-sm font-semibold text-success">{completed}!</p>
	{/if}
</FilterSection>
