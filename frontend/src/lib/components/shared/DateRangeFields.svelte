<!-- Start and end of something in an editor, whole days or timed. The parent converts and checks them. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import DateInput from './DateInput.svelte';

	interface End {
		id: string;
		label: string;
		defaultTime?: string;
		onchange: () => void;
	}

	interface Props {
		start: string;
		end: string;
		startField: End;
		endField: End;
		allDay: boolean;
		onAllDay: (event: Event) => void;
		/** The key of what is wrong with them. */
		error?: string | null;
		/** Its dates can limit what is picked. */
		collection?: Collection | null;
		/** Time zones, for timed ones only. */
		children?: Snippet;
	}

	let {
		start = $bindable(),
		end = $bindable(),
		startField,
		endField,
		allDay,
		onAllDay,
		error,
		collection = null,
		children
	}: Props = $props();

	let constrain = $state(true);
	const limits = $derived.by(() => {
		if (!constrain || !collection?.start_date || !collection.end_date) return {};
		return allDay
			? { min: collection.start_date, max: collection.end_date }
			: { min: `${collection.start_date}T00:00`, max: `${collection.end_date}T23:59` };
	});
</script>

<div class="grid items-start gap-4 sm:grid-cols-2">
	<div class="min-w-0">
		<label class="field-label" for={startField.id}>{startField.label}</label>
		<DateInput
			id={startField.id}
			bind:value={start}
			onchange={startField.onchange}
			showTime={!allDay}
			defaultTime={startField.defaultTime}
			{...limits}
		/>
	</div>
	<div class="min-w-0">
		<label class="field-label" for={endField.id}>{endField.label}</label>
		<DateInput
			id={endField.id}
			bind:value={end}
			onchange={endField.onchange}
			showTime={!allDay}
			defaultView={start}
			defaultTime={endField.defaultTime}
			{...limits}
		/>
	</div>
</div>
{#if error}<p class="text-sm text-error" role="alert">{$t(error)}</p>{/if}

<div class="flex flex-wrap gap-x-6 gap-y-3">
	<label class="flex cursor-pointer items-center gap-2 text-sm">
		<input
			type="checkbox"
			class="toggle toggle-primary toggle-sm"
			checked={allDay}
			onchange={onAllDay}
		/>
		{$t('adventures.all_day')}
	</label>
	{#if collection}
		<label class="flex cursor-pointer items-center gap-2 text-sm">
			<input type="checkbox" class="toggle toggle-primary toggle-sm" bind:checked={constrain} />
			{$t('adventures.date_constrain')}
		</label>
	{/if}
</div>

{#if !allDay}{@render children?.()}{/if}
