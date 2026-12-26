<!-- The booking of something in an editor: its number, price, link and rating. -->
<script lang="ts">
	import type { Component } from 'svelte';
	import { t } from 'svelte-i18n';
	import { normalizeLink } from '#lib/location-save.js';
	import { toMoneyValue } from '#lib/money.js';
	import TicketIcon from '~icons/mdi/ticket-confirmation-outline';
	import EditorSection from './EditorSection.svelte';
	import MoneyInput from './MoneyInput.svelte';
	import StarInput from './StarInput.svelte';

	interface Props {
		title?: string;
		icon?: Component<any>;
		priceLabel?: string;
		/** Why the rating cannot be set here. */
		ratingNote?: string | null;
		number?: string | null;
		/** What the number is called; without one it is not asked for. */
		numberLabel?: string | null;
		numberPlaceholder?: string;
		price: number | null;
		currency: string | null;
		preferredCurrency: string;
		link: string;
		/** NaN: not rated. */
		rating: number;
	}

	let {
		title = $t('lodging.booking'),
		icon = TicketIcon,
		priceLabel = $t('adventures.price'),
		ratingNote = null,
		number = $bindable(),
		numberLabel = null,
		numberPlaceholder,
		price = $bindable(),
		currency = $bindable(),
		preferredCurrency,
		link = $bindable(),
		rating = $bindable()
	}: Props = $props();

	const money = $derived(
		price === null
			? { amount: null, currency: currency || preferredCurrency }
			: toMoneyValue(price, currency, preferredCurrency)
	);
	let linkError = $state('');
	let linkInput: HTMLInputElement | undefined = $state();

	/** The link as it is saved; undefined, after marking it, when it is not one. */
	export function checkedLink() {
		try {
			return normalizeLink(link ?? '');
		} catch {
			linkError = $t('adventures.invalid_link');
			linkInput?.focus();
			return undefined;
		}
	}
</script>

<EditorSection {title} {icon}>
	{#if numberLabel}
		<div>
			<label class="field-label" for="reservation">{numberLabel}</label>
			<input
				type="text"
				id="reservation"
				bind:value={number}
				maxlength="100"
				class="input w-full"
				placeholder={numberPlaceholder}
			/>
		</div>
	{/if}

	<MoneyInput
		label={priceLabel}
		value={money}
		defaultCurrency={preferredCurrency}
		on:change={(event) => {
			price = event.detail.amount;
			currency = event.detail.currency || preferredCurrency;
		}}
	/>

	<div>
		<label class="field-label" for="link">{$t('adventures.link')}</label>
		<input
			type="url"
			id="link"
			bind:this={linkInput}
			bind:value={link}
			oninput={() => (linkError = '')}
			aria-invalid={linkError ? 'true' : undefined}
			aria-describedby={linkError ? 'link-error' : undefined}
			class={['input w-full', linkError && 'input-error']}
			placeholder={$t('transportation.enter_link')}
		/>
		{#if linkError}
			<p id="link-error" class="mt-1 text-sm text-error" role="alert">{linkError}</p>
		{/if}
	</div>

	<div>
		<span class="field-label">{$t('adventures.rating')}</span>
		<StarInput
			size="lg"
			value={rating || null}
			onchange={(value) => (rating = value ?? NaN)}
			label={$t('adventures.rating')}
			disabled={Boolean(ratingNote)}
		/>
		{#if ratingNote}<p class="mt-1 text-sm text-base-content/70">{ratingNote}</p>{/if}
	</div>
</EditorSection>
