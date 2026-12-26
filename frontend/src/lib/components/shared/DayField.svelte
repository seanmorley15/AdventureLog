<!-- The day of something in a trip, kept within the trip unless that is turned off. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import DateInput from './DateInput.svelte';

	interface Props {
		value: string | null;
		collection: Collection;
		readonly?: boolean;
	}

	let { value = $bindable(), collection, readonly = false }: Props = $props();
	let constrain = $state(true);
	const hasDates = $derived(Boolean(collection.start_date && collection.end_date));
</script>

<div>
	<label class="field-label" for="date">{$t('adventures.date')}</label>
	<DateInput
		id="date"
		{readonly}
		min={(constrain && collection.start_date) || undefined}
		max={(constrain && collection.end_date) || undefined}
		bind:value
		clearable={!readonly}
	/>
</div>
{#if hasDates && !readonly}
	<label class="flex cursor-pointer items-center gap-2 text-sm">
		<input type="checkbox" class="toggle toggle-primary toggle-sm" bind:checked={constrain} />
		{$t('adventures.date_constrain')}
	</label>
{/if}
