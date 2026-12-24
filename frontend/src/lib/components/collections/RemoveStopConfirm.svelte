<script lang="ts">
	import { onMount } from 'svelte';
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

	let dialog: HTMLDialogElement;
	const uid = $props.id();
	const titleId = `remove-stop-${uid}`;
	let deleteVisit = $state(false);
	let confirmed = false;

	const date = $derived(
		visit ? visitDateRange(visit.start_date, visit.end_date, intlLocale($locale)) : ''
	);
	const who = $derived((visit?.travelers ?? []).map(travelerName).join(', '));

	onMount(() => dialog.showModal());

	function confirm() {
		confirmed = true;
		dialog.close();
	}
</script>

<!-- Closing (Cancel, Escape, the backdrop or the confirm) tells the parent which it was. -->
<dialog
	bind:this={dialog}
	class="modal"
	aria-labelledby={titleId}
	onclose={() => (confirmed ? onconfirm(canDelete && deleteVisit) : oncancel())}
>
	<div class="modal-box max-w-md">
		<h3 id={titleId} class="text-lg font-bold">
			{$t('itinerary.remove_stop_title', { values: { name } })}
		</h3>
		<p class="py-3 text-sm text-base-content/70">
			{#if date && who}
				{$t('itinerary.remove_stop_keeps_visit_with', { values: { date, who } })}
			{:else if date}
				{$t('itinerary.remove_stop_keeps_visit', { values: { date } })}
			{:else}
				{$t('itinerary.remove_stop_keeps_visit_undated')}
			{/if}
		</p>
		{#if canDelete}
			<label class="label cursor-pointer justify-start gap-3 whitespace-normal">
				<input
					type="checkbox"
					class="checkbox checkbox-error checkbox-sm"
					bind:checked={deleteVisit}
				/>
				<span class="text-sm">{$t('itinerary.remove_stop_delete_visit')}</span>
			</label>
		{/if}
		<div class="modal-action">
			<form method="dialog">
				<button class="btn btn-outline">{$t('adventures.cancel')}</button>
			</form>
			<button
				type="button"
				class={['btn', deleteVisit ? 'btn-error' : 'btn-primary']}
				onclick={confirm}
			>
				{deleteVisit ? $t('itinerary.remove_stop_and_visit') : $t('itinerary.remove_from_plan')}
			</button>
		</div>
	</div>
	<form method="dialog" class="modal-backdrop"><button>{$t('adventures.cancel')}</button></form>
</dialog>
