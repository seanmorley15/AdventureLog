<script lang="ts">
	import CalendarRemove from '~icons/mdi/calendar-remove';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t, locale } from 'svelte-i18n';
	import type { Visit } from '#lib/types.js';
	import { intlLocale } from '#lib/i18n-locales.js';
	import { travelerName } from '#lib/travelers.js';
	import { visitDateRange } from '#lib/visit-dates.js';

	/**
	 * Asked before a stop that was marked visited leaves the plan. The visit stays in the trip;
	 * the location owner may also delete it, for everyone (unticked by default).
	 */
	interface Props {
		name: string;
		visit: Visit | null;
		/** The current user owns the location, so may delete the visit. */
		canDelete: boolean;
		onconfirm: (deleteVisit: boolean) => void;
		oncancel: () => void;
	}

	let { name, visit, canDelete, onconfirm, oncancel }: Props = $props();

	let deleteVisit = $state(false);

	const date = $derived(
		visit ? visitDateRange(visit.start_date, visit.end_date, intlLocale($locale)) : ''
	);
	const who = $derived((visit?.travelers ?? []).map(travelerName).join(', '));
</script>

<AppDialog
	size="sm"
	icon={CalendarRemove}
	tone={deleteVisit ? 'error' : 'primary'}
	title={$t('itinerary.remove_stop_title', { values: { name } })}
	onClose={oncancel}
>
	<p class="text-base-content/80">
		{#if date && who}
			{$t('itinerary.remove_stop_keeps_visit_with', { values: { date, who } })}
		{:else if date}
			{$t('itinerary.remove_stop_keeps_visit', { values: { date } })}
		{:else}
			{$t('itinerary.remove_stop_keeps_visit_undated')}
		{/if}
	</p>
	{#if canDelete}
		<label class="filter-option mt-3">
			<input type="checkbox" class="checkbox checkbox-error" bind:checked={deleteVisit} />
			<span class="text-sm">{$t('itinerary.remove_stop_delete_visit')}</span>
		</label>
	{/if}
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" onclick={close}>{$t('adventures.cancel')}</button>
		<button
			type="button"
			class={['btn', deleteVisit ? 'btn-error' : 'btn-primary']}
			onclick={() => onconfirm(canDelete && deleteVisit)}
		>
			{deleteVisit ? $t('itinerary.remove_stop_and_visit') : $t('itinerary.remove_from_plan')}
		</button>
	{/snippet}
</AppDialog>
