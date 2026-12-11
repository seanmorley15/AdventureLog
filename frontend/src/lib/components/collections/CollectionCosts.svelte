<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import { DEFAULT_CURRENCY } from '#lib/money.js';
	import {
		buildCostEntries,
		summarizeCostEntries,
		type CostStatus
	} from '#lib/collections/costs.js';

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
	// Only trips that track bookings get the status split, so others look as before.
	const tracksBookings = $derived(
		summary.some((group) => group.statuses.some((row) => row.status !== 'unset'))
	);

	const STATUS_DOT: Record<CostStatus, string> = {
		paid: 'bg-success',
		deposit_paid: 'bg-info',
		reserved: 'bg-warning',
		not_booked: 'bg-error',
		unset: 'bg-base-content/30'
	};

	function statusLabel(status: CostStatus) {
		return $t(status === 'unset' ? 'booking.status_unset' : `booking.${status}`);
	}
</script>

<div class="card bg-base-200 shadow-xl">
	<div class="card-body space-y-4">
		<h3 class="card-title text-lg">{$t('collections.trip_costs')}</h3>
		{#if summary.length === 0}
			<p class="text-sm opacity-70">{$t('collections.no_priced_items')}</p>
		{:else}
			{#each summary as group (group.currency)}
				<div class="space-y-2 rounded-lg bg-base-300 p-3">
					<div class="flex items-center justify-between">
						<span class="badge badge-outline badge-sm">{group.currency}</span>
						<span class="text-lg font-bold">{group.formattedTotal}</span>
					</div>
					{#each group.categories as category (`${group.currency}-${category.category}`)}
						<div class="flex items-center justify-between text-sm">
							<span class="opacity-70">{category.label} ({category.count})</span>
							<span class="font-semibold">{category.formattedTotal}</span>
						</div>
					{/each}
					{#if tracksBookings}
						<div class="space-y-2 border-t border-base-content/10 pt-2">
							<p class="text-xs font-semibold uppercase tracking-wide opacity-60">
								{$t('booking.by_status')}
							</p>
							{#each group.statuses as row (`${group.currency}-${row.status}`)}
								<div class="flex items-center justify-between text-sm">
									<span class="flex items-center gap-2 opacity-70">
										<span class="h-2 w-2 shrink-0 rounded-full {STATUS_DOT[row.status]}"></span>
										{statusLabel(row.status)} ({row.count})
									</span>
									<span class="font-semibold">{row.formattedTotal}</span>
								</div>
							{/each}
						</div>
					{/if}
				</div>
			{/each}
		{/if}
	</div>
</div>
