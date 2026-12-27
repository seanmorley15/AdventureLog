<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import { DEFAULT_CURRENCY } from '#lib/money.js';
	import { buildCostEntries, summarizeCostEntries } from '#lib/collections/costs.js';

	import CashMultiple from '~icons/mdi/cash-multiple';

	interface Props {
		collection: Collection;
		currency?: string;
	}

	let { collection, currency = DEFAULT_CURRENCY }: Props = $props();

	const locale = Intl.DateTimeFormat().resolvedOptions().locale;
	const labels = $derived({
		lodging: $t('adventures.lodging'),
		transportation: $t('adventures.transportation'),
		location: $t('locations.locations')
	});
	const summary = $derived(
		summarizeCostEntries(buildCostEntries(collection, currency), locale, labels)
	);
</script>

<section class="card border border-base-300 bg-base-200">
	<div class="card-body gap-4 p-4 sm:p-5">
		<div class="flex items-center gap-3">
			<CashMultiple class="icon-tile text-primary" />
			<h2 class="text-lg font-bold">{$t('collection.costs')}</h2>
		</div>
		{#if summary.length === 0}
			<p class="text-sm text-base-content/70">{$t('collections.no_priced_items')}</p>
		{:else}
			<div class="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-3">
				{#each summary as group (group.currency)}
					<div class="space-y-2 rounded-xl bg-base-100 p-4">
						<p class="text-xs font-medium text-base-content/70">{group.currency}</p>
						<p class="mb-3 text-2xl font-bold tabular-nums">{group.formattedTotal}</p>
						{#each group.categories as category (`${group.currency}-${category.category}-${category.kind ?? ''}`)}
							<div class="flex items-center justify-between text-sm">
								<span class="text-base-content/70">
									{category.label} ({category.count})
									{#if category.kind}
										<span class="badge badge-xs ms-1">
											{category.kind === 'actual'
												? $t('collections.cost_actual')
												: $t('collections.cost_expected')}
										</span>
									{/if}
								</span>
								<span class="font-semibold tabular-nums">{category.formattedTotal}</span>
							</div>
						{/each}
					</div>
				{/each}
			</div>
		{/if}
	</div>
</section>
