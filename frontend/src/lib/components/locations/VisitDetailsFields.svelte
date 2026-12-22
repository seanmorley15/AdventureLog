<script module lang="ts">
	import { page } from '$app/state';
	import { DEFAULT_CURRENCY, toMoneyValue } from '#lib/money.js';
	import type { MoneyValue, Visit } from '#lib/types.js';

	const preferredCurrency = (): string => page.data?.user?.default_currency || DEFAULT_CURRENCY;

	/** A visit's cost for the form; with none, it starts empty in the user's preferred currency. */
	export function visitCostValue(visit?: Pick<Visit, 'cost' | 'cost_currency'> | null): MoneyValue {
		return toMoneyValue(visit?.cost ?? null, visit?.cost_currency, preferredCurrency());
	}
</script>

<script lang="ts">
	import { t } from 'svelte-i18n';
	import StarInput from '../shared/StarInput.svelte';
	import MoneyInput from '../shared/MoneyInput.svelte';

	interface Props {
		/** 1–5, or null when not rated. */
		rating: number | null;
		notes: string | null;
		/** Start it with `visitCostValue`, so its currency is always set. */
		cost: MoneyValue;
		disabled?: boolean;
	}

	let {
		rating = $bindable(),
		notes = $bindable(),
		cost = $bindable(),
		disabled = false
	}: Props = $props();

	const uid = $props.id();
</script>

<!-- A visit's note, rating and cost: the location's visit form and the planner's "Add visit details". -->
<div>
	<label class="field-label" for="{uid}-notes">{$t('adventures.notes')}</label>
	<textarea
		id="{uid}-notes"
		class="textarea textarea-bordered w-full mt-1 bg-base-100/80 focus:bg-base-100"
		rows="3"
		placeholder={$t('adventures.notes_placeholder') + '...'}
		bind:value={notes}
		{disabled}
	></textarea>
</div>

<div>
	<span class="field-label">{$t('visits.visit_rating')}</span>
	<div class="mt-1">
		<StarInput
			value={rating}
			onchange={(value) => (rating = value)}
			label={$t('visits.visit_rating')}
			{disabled}
		/>
	</div>
</div>

<MoneyInput
	label={$t('visits.visit_cost')}
	value={cost}
	defaultCurrency={preferredCurrency()}
	on:change={(event) => (cost = event.detail)}
/>
