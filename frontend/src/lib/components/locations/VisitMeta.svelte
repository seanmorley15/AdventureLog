<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Visit } from '#lib/types.js';
	import { formatMoney, toMoneyValue } from '#lib/money.js';
	import CardRating from '../cards/parts/CardRating.svelte';

	interface Props {
		visit: Pick<Visit, 'rating' | 'cost' | 'cost_currency'>;
		class?: string;
	}

	let { visit, class: className = '' }: Props = $props();
</script>

<!-- A visit's rating and cost, read-only; nothing when it has neither. -->
{#if visit.rating || visit.cost != null}
	<div class="flex flex-wrap items-center gap-2 {className}">
		<CardRating rating={visit.rating} />
		{#if visit.cost != null}
			<span class="badge badge-ghost badge-sm" title={$t('visits.visit_cost')}>
				{formatMoney(toMoneyValue(visit.cost, visit.cost_currency))}
			</span>
		{/if}
	</div>
{/if}
