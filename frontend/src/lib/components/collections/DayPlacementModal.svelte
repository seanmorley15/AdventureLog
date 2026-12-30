<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t } from 'svelte-i18n';
	import type { CollectionItineraryDay, Location } from '#lib/types.js';
	import { formatDisplayDate, type DateFormatPreference } from '#lib/dateFormat.js';
	import {
		clockValue,
		followsOwnDates,
		GLOBAL_TYPES,
		SPAN_TYPES,
		spanEndFromRecord,
		spanEndFromVisit,
		spanEndOptions,
		type PlacementPayload,
		type PlanRow,
		dayPinColor
	} from '#lib/collections/plan.js';
	import CalendarPlus from '~icons/mdi/calendar-plus';
	import MapMarker from '~icons/mdi/map-marker';
	import LightbulbOutline from '~icons/mdi/lightbulb-outline';
	import Earth from '~icons/mdi/earth';
	import Check from '~icons/mdi/check';

	interface Props {
		mode: 'edit' | 'add';
		row: PlanRow;
		days: CollectionItineraryDay[];
		dateFormat: DateFormatPreference;
		initialDayIndex?: number | null;
		onSave: (payload: PlacementPayload) => Promise<boolean>;
		onClose: () => void;
		/** Open the record's own editor, where a journey's arrival is changed. */
		onEditRecord?: () => void;
	}

	let {
		mode,
		row,
		days,
		dateFormat,
		initialDayIndex = null,
		onSave,
		onClose,
		onEditRecord
	}: Props = $props();

	const uid = $props.id();
	let saving = $state(false);

	// Days without dates: a trip with no start date. A booking already on a day there keeps the
	// span the user chose (`followsOwnDates`).
	const tripDated = $derived(days.some((d) => Boolean(d.date)));
	const onADay = $derived(mode !== 'add' && Boolean(row.item?.day_index));

	/** A location newly put on a day starts with the length of its visit there, if it has one. */
	function visitEnd(index: number | null | undefined): number | null {
		return row.type === 'location' && row.object && index && !onADay
			? spanEndFromVisit(row.object as Location, index, days)
			: null;
	}

	// The dialog is mounted per edit, so the form starts from the props once.
	function initialForm() {
		const item = mode !== 'add' ? row.item : null;
		const index = item ? item.day_index : initialDayIndex;
		// A booking with both dates shows the end of its own length, even past the trip.
		const dated = followsOwnDates(row.type, row.object, { tripDated, onADay });
		const ownEnd =
			dated && index && row.type && row.object
				? spanEndFromRecord(row.type, row.object, index)
				: null;
		return {
			where: item?.is_global ? 'global' : index ? `day:${index}` : 'ideas',
			index: item?.is_global ? null : (index ?? null),
			spanEnd: dated ? ownEnd : (item?.span_end_index ?? visitEnd(index)),
			isOptional: Boolean(item?.is_optional),
			startTime: clockValue(item?.start_time),
			endTime: clockValue(item?.end_time)
		};
	}

	const initial = initialForm();
	let where = $state(initial.where);
	let spanEnd = $state<number | null>(initial.spanEnd);
	let isOptional = $state(initial.isOptional);
	let startTime = $state(initial.startTime);
	let endTime = $state(initial.endTime);
	let position = $state<'first' | 'last' | null>(null);

	const dayIndex = $derived(where.startsWith('day:') ? Number(where.slice(4)) : null);
	// A lodging or transport with both dates keeps its own length unless the user picks an end.
	const datedBooking = $derived(followsOwnDates(row.type, row.object, { tripDated, onADay }));
	let lengthChosen = $state(false);
	// Ends past the last day (the plan stops at the last day, the booking keeps its dates). The
	// booking's own end stays on offer after an in-trip end is picked, so the user can go back.
	const ownEnd = $derived(
		datedBooking && dayIndex !== null && row.type && row.object
			? spanEndFromRecord(row.type, row.object, dayIndex)
			: null
	);
	// A transport with both dates has a fixed end: the plan never changes its arrival.
	const endOptions = $derived(
		dayIndex === null
			? { fixed: false, sameDay: true, inTrip: [], afterTrip: [] }
			: spanEndOptions(row.type, row.object, dayIndex, days.length, ownEnd, spanEnd)
	);
	const fixedEndLabel = $derived.by(() => {
		if (!endOptions.fixed) return '';
		if (endOptions.sameDay) return $t('itinerary.same_day');
		const day = days.find((d) => d.index === endOptions.inTrip[0]);
		if (day) return dayLabel(day);
		return $t('itinerary.day_n_after_trip', { values: { n: endOptions.afterTrip[0] } });
	});
	const afterTripEnds = $derived(endOptions.afterTrip);
	const canSpan = $derived(Boolean(row.type && SPAN_TYPES.includes(row.type)) && dayIndex !== null);
	const canBeGlobal = $derived(Boolean(row.type && GLOBAL_TYPES.includes(row.type)));
	const laterDays = $derived(days.filter((d) => endOptions.inTrip.includes(d.index ?? 0)));
	const dense = $derived(days.length > 10);
	const name = $derived(row.object && 'name' in row.object ? row.object.name : '');

	function pick(value: string) {
		if (where === value) return;
		where = value;
		handleWhereChange();
	}

	const summary = $derived.by(() => {
		if (where === 'ideas') return $t('itinerary.ideas');
		if (where === 'global') return $t('itinerary.trip_wide');
		const day = days.find((d) => d.index === dayIndex);
		return day ? dayLabel(day) : '';
	});

	function dayLabel(day: CollectionItineraryDay): string {
		const title = $t('itinerary.day_n', { values: { n: day.index } });
		const date = day.date ? formatDisplayDate(day.date, dateFormat) : '';
		return [title, date, day.name].filter(Boolean).join(' · ');
	}

	// A stay is chosen by the day it is checked out of, as the plan shows it: the one after its last
	// night. `spanEnd` is that last night, null for a single one.
	function checkoutLabel(lastNight: number): string {
		const out = days.find((day) => day.index === lastNight + 1);
		return [
			out ? dayLabel(out) : $t('itinerary.day_n_after_trip', { values: { n: lastNight + 1 } }),
			$t('itinerary.n_nights', { values: { count: lastNight - (dayIndex ?? lastNight) + 1 } })
		].join(' · ');
	}
	const endName = $derived(
		$t(row.type === 'lodging' ? 'itinerary.check_out' : 'itinerary.ends_on')
	);

	let previousIndex: number | null = initial.index;

	// Moving keeps the length. A dated booking's end comes from its own dates and may fall past
	// the trip (the server clips only the plan span); anything else is clamped to the last day.
	function handleWhereChange() {
		const next = dayIndex;
		if (next === null) {
			spanEnd = null;
		} else if (datedBooking && !lengthChosen && row.type && row.object) {
			spanEnd = spanEndFromRecord(row.type, row.object, next);
		} else if (row.type === 'location' && !onADay && !lengthChosen) {
			spanEnd = visitEnd(next);
		} else if (spanEnd !== null && previousIndex !== null) {
			const length = spanEnd - previousIndex;
			const shifted = datedBooking ? next + length : Math.min(next + length, days.length);
			spanEnd = length > 0 && shifted > next ? shifted : null;
		}
		previousIndex = next;
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		saving = true;
		try {
			const onDay = dayIndex !== null;
			const ok = await onSave({
				day_index: dayIndex,
				is_global: where === 'global',
				// Left out unless the user picked an end: the booking then keeps its own length.
				span_end_index:
					datedBooking && !lengthChosen
						? undefined
						: canSpan && spanEnd && dayIndex !== null && spanEnd > dayIndex
							? spanEnd
							: null,
				is_optional: where === 'global' ? false : isOptional,
				start_time: onDay && startTime ? startTime : null,
				end_time: onDay && endTime ? endTime : null,
				position: mode === 'edit' && onDay ? position : null
			});
			if (ok) onClose();
		} finally {
			saving = false;
		}
	}
</script>

<AppDialog
	icon={CalendarPlus}
	title={mode === 'add' ? $t('itinerary.add_to_plan') : $t('itinerary.edit_placement')}
	subtitle={name}
	busy={saving}
	{onClose}
>
	<form id="{uid}-form" class="space-y-4" onsubmit={submit}>
		<section class="space-y-2">
			<h2 class="flex items-center gap-1.5 text-sm font-semibold text-base-content/70">
				<MapMarker class="h-4 w-4" />
				{$t('itinerary.where')}
			</h2>

			<div class="flex flex-wrap gap-2" role="radiogroup" aria-label={$t('itinerary.where')}>
				<button
					type="button"
					role="radio"
					aria-checked={where === 'ideas'}
					class="btn btn-sm rounded-full {where === 'ideas' ? 'btn-primary' : 'btn-outline'}"
					onclick={() => pick('ideas')}
				>
					<LightbulbOutline class="h-4 w-4" />
					{$t('itinerary.ideas')}
				</button>
				{#if canBeGlobal}
					<button
						type="button"
						role="radio"
						aria-checked={where === 'global'}
						class="btn btn-sm rounded-full {where === 'global' ? 'btn-primary' : 'btn-outline'}"
						onclick={() => pick('global')}
					>
						<Earth class="h-4 w-4" />
						{$t('itinerary.trip_wide')}
					</button>
				{/if}
			</div>

			{#if days.length}
				<div
					class="grid max-h-56 gap-2 overflow-y-auto overscroll-contain p-1 {dense
						? 'grid-cols-3 sm:grid-cols-4'
						: 'grid-cols-2 sm:grid-cols-3'}"
					role="radiogroup"
					aria-label={$t('itinerary.jump_to_day')}
				>
					{#each days as day (day.id)}
						{@const selected = where === `day:${day.index}`}
						{@const color = dayPinColor(day.index ?? 1)}
						<button
							type="button"
							role="radio"
							aria-checked={selected}
							{@attach (node) => {
								if (selected) node.scrollIntoView({ block: 'nearest' });
							}}
							style="--day-color: {color}; border-color: {color}; {selected
								? `background-color: color-mix(in oklab, ${color} 18%, transparent); box-shadow: 0 0 0 2px ${color};`
								: ''}"
							class="relative flex min-w-0 flex-col items-start rounded-xl border-2 text-start transition hover:bg-base-200 {dense
								? 'px-2 py-1.5'
								: 'px-3 py-2'} {selected ? '' : 'bg-base-100 opacity-80 hover:opacity-100'}"
							onclick={() => pick(`day:${day.index}`)}
						>
							<span class="text-sm font-bold">
								{$t('itinerary.day_n', { values: { n: day.index } })}
							</span>
							<span class="w-full truncate text-xs text-base-content/70">
								{day.date
									? formatDisplayDate(day.date, dateFormat, dense ? { year: '2-digit' } : {})
									: (day.name ?? '')}
							</span>
							{#if !dense && day.date && day.name}
								<span class="w-full truncate text-xs text-base-content/70">{day.name}</span>
							{/if}
							{#if selected}
								<Check class="absolute top-1.5 end-1.5 h-4 w-4" style="color: {color}" />
							{/if}
						</button>
					{/each}
				</div>
			{/if}
		</section>

		{#if canSpan && endOptions.fixed}
			<!-- A dated journey's end is its arrival day, which the plan never changes. -->
			<div class="flex flex-col">
				<span class="field-label">{$t('itinerary.arrives')}</span>
				<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
					<span data-testid="placement-fixed-end">{fixedEndLabel}</span>
					{#if onEditRecord}
						<button type="button" class="btn btn-outline btn-sm" onclick={onEditRecord}>
							{$t('itinerary.change_arrival')}
						</button>
					{/if}
				</div>
			</div>
		{:else if canSpan}
			<label class="flex flex-col" for="placement-end">
				<span class="field-label">{endName}</span>
				<select
					id="placement-end"
					class="select w-full"
					bind:value={spanEnd}
					onchange={() => (lengthChosen = true)}
				>
					<option value={null}>
						{row.type === 'lodging' && dayIndex
							? checkoutLabel(dayIndex)
							: $t('itinerary.same_day')}
					</option>
					{#each laterDays as day (day.id)}
						<option value={day.index}>
							{row.type === 'lodging' && day.index ? checkoutLabel(day.index) : dayLabel(day)}
						</option>
					{/each}
					{#each afterTripEnds as end (end)}
						<option value={end}>
							{row.type === 'lodging'
								? checkoutLabel(end)
								: $t('itinerary.day_n_after_trip', { values: { n: end } })}
						</option>
					{/each}
				</select>
			</label>
		{/if}

		{#if dayIndex !== null}
			<div class="grid grid-cols-2 gap-3">
				<label class="flex flex-col" for="placement-start">
					<span class="field-label"
						>{$t(row.type === 'lodging' ? 'itinerary.check_in_time' : 'itinerary.start_time')}</span
					>
					<input id="placement-start" type="time" class="input w-full" bind:value={startTime} />
				</label>
				<label class="flex flex-col" for="placement-end-time">
					<span class="field-label"
						>{$t(row.type === 'lodging' ? 'itinerary.check_out_time' : 'itinerary.end_time')}</span
					>
					<input id="placement-end-time" type="time" class="input w-full" bind:value={endTime} />
				</label>
			</div>
			{#if startTime || endTime}
				<button
					type="button"
					class="btn btn-ghost btn-sm"
					onclick={() => {
						startTime = '';
						endTime = '';
					}}>{$t('itinerary.all_day')}</button
				>
			{/if}
		{/if}

		{#if where !== 'global'}
			{#if mode === 'edit' && dayIndex !== null}
				<div
					class="flex flex-wrap items-center gap-2"
					role="group"
					aria-label={$t('itinerary.position_in_day')}
				>
					{#each ['first', 'last'] as const as choice (choice)}
						<button
							type="button"
							aria-pressed={position === choice}
							class="btn btn-sm rounded-full {position === choice ? 'btn-primary' : 'btn-outline'}"
							onclick={() => (position = position === choice ? null : choice)}
						>
							{choice === 'first' ? $t('itinerary.position_first') : $t('itinerary.position_last')}
						</button>
					{/each}
				</div>
			{/if}
			<label class="field-toggle" for="placement-optional">
				<input
					id="placement-optional"
					type="checkbox"
					class="toggle toggle-primary"
					bind:checked={isOptional}
				/>
				<span class="font-semibold text-base-content">{$t('itinerary.optional')}</span>
			</label>
		{/if}
	</form>
	{#snippet footer({ close })}
		<p class="me-auto min-w-0 self-center truncate text-sm text-base-content/70 max-sm:hidden">
			{summary}
		</p>
		<button type="button" class="btn btn-outline" disabled={saving} onclick={close}
			>{$t('adventures.cancel')}</button
		>
		<button type="submit" form="{uid}-form" class="btn btn-primary" disabled={saving}>
			{#if saving}<span class="loading loading-spinner loading-sm"></span>{/if}
			{mode === 'add' ? $t('itinerary.add_to_plan') : $t('notes.save')}
		</button>
	{/snippet}
</AppDialog>
