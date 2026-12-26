<script lang="ts">
	import DeleteIcon from '~icons/mdi/delete-outline';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t, locale } from 'svelte-i18n';
	import type { Visit } from '#lib/types.js';
	import type { RemoveChoice } from '#lib/collections/plan.js';
	import { intlLocale } from '#lib/i18n-locales.js';
	import { travelerName } from '#lib/travelers.js';
	import { visitDateRange } from '#lib/visit-dates.js';

	/**
	 * How far something on the plan should go: off its day, out of the collection, or deleted. A
	 * visit marked on the stop stays in the trip; the location's owner may also delete it, for
	 * everyone (unticked by default).
	 */
	interface Props {
		name: string;
		choices: RemoveChoice[];
		dayIndex: number | null;
		/** It is also planned on another day, so taking it off this one does not put it in Ideas. */
		onOtherDays: boolean;
		isLocation: boolean;
		/** The stop was marked visited, with this visit when it is known. */
		visited: boolean;
		visit: Visit | null;
		canDeleteVisit: boolean;
		busy?: boolean;
		onconfirm: (choice: RemoveChoice, deleteVisit: boolean) => void;
		onclose: () => void;
	}

	let {
		name,
		choices,
		dayIndex,
		onOtherDays,
		isLocation,
		visited,
		visit,
		canDeleteVisit,
		busy = false,
		onconfirm,
		onclose
	}: Props = $props();

	// Read once: the dialog opens for one row.
	// svelte-ignore state_referenced_locally
	let choice = $state<RemoveChoice>(choices[0]);
	let deleteVisit = $state(false);
	const uid = $props.id();

	const date = $derived(
		visit ? visitDateRange(visit.start_date, visit.end_date, intlLocale($locale)) : ''
	);
	const who = $derived((visit?.travelers ?? []).map(travelerName).join(', '));
	const visitNote = $derived(
		date && who
			? $t('itinerary.remove_stop_keeps_visit_with', { values: { date, who } })
			: date
				? $t('itinerary.remove_stop_keeps_visit', { values: { date } })
				: $t('itinerary.remove_stop_keeps_visit_undated')
	);
	const text = $derived<Record<RemoveChoice, { label: string; hint: string }>>({
		day: {
			label: $t('itinerary.remove_off_day', { values: { n: dayIndex ?? 1 } }),
			hint: visited
				? visitNote
				: $t(onOtherDays ? 'itinerary.remove_off_day_stays' : 'itinerary.remove_off_day_ideas')
		},
		collection: {
			label: $t('adventures.remove_from_collection'),
			hint: $t('itinerary.remove_from_collection_hint')
		},
		delete: {
			label: $t('itinerary.remove_delete'),
			hint: $t(
				isLocation ? 'itinerary.remove_delete_location_hint' : 'itinerary.remove_delete_hint'
			)
		}
	});
	const danger = $derived(choice === 'delete' || (choice === 'day' && deleteVisit));
</script>

<AppDialog
	size="sm"
	icon={DeleteIcon}
	tone={danger ? 'error' : 'primary'}
	title={$t('itinerary.remove_title', { values: { name } })}
	{busy}
	onClose={onclose}
>
	<fieldset class="flex flex-col gap-2">
		<legend class="sr-only">{$t('itinerary.remove_title', { values: { name } })}</legend>
		{#each choices as option (option)}
			<label
				class={[
					'flex cursor-pointer items-start gap-3 rounded-box border p-3 transition-colors',
					choice === option ? 'border-primary bg-primary/5' : 'border-base-300 hover:bg-base-200'
				]}
			>
				<input
					type="radio"
					name="{uid}-choice"
					class="radio radio-primary radio-sm mt-0.5"
					value={option}
					bind:group={choice}
				/>
				<span class="min-w-0">
					<span class="block font-semibold">{text[option].label}</span>
					<span class="block text-sm text-base-content/70">{text[option].hint}</span>
				</span>
			</label>
		{/each}
	</fieldset>
	{#if choice === 'day' && visited && canDeleteVisit}
		<label class="filter-option mt-3">
			<input type="checkbox" class="checkbox checkbox-error" bind:checked={deleteVisit} />
			<span class="text-sm">{$t('itinerary.remove_stop_delete_visit')}</span>
		</label>
	{/if}
	{#snippet footer({ close })}
		<button type="button" class="btn btn-outline" disabled={busy} onclick={close}
			>{$t('adventures.cancel')}</button
		>
		<button
			type="button"
			class={['btn', danger ? 'btn-error' : 'btn-primary']}
			disabled={busy}
			onclick={() => onconfirm(choice, choice === 'day' && canDeleteVisit && deleteVisit)}
		>
			{#if busy}<span class="loading loading-spinner loading-sm"></span>{/if}
			{choice === 'delete' ? $t('adventures.delete') : $t('adventures.remove')}
		</button>
	{/snippet}
</AppDialog>
