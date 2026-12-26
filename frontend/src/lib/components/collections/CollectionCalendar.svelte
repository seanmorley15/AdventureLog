<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import type { DateFormatPreference } from '#lib/dateFormat.js';
	import CalendarComponent from '#lib/components/calendar/Calendar.svelte';
	import CalendarAgenda from '#lib/components/calendar/CalendarAgenda.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import ViewAgenda from '~icons/mdi/view-agenda';
	import ViewModule from '~icons/mdi/view-module';
	import ViewWeek from '~icons/mdi/view-week';
	import EventDetailsModal from '#lib/components/calendar/EventDetailsModal.svelte';
	import {
		buildCollectionCalendarEvents,
		collectionCalendarInitialDate,
		collectionTimezoneModes,
		resolveCollectionTimezoneMode
	} from '#lib/calendar/events.js';
	import type { CalendarDisplayEvent, CalendarTimezoneMode } from '#lib/calendar/types.js';
	import CalendarIcon from '~icons/mdi/calendar';

	interface Props {
		collection: Collection;
		dateFormat?: DateFormatPreference;
	}

	let { collection, dateFormat }: Props = $props();

	const userTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	// "Trip timezone" draws every event in the trip's zone; a trip without one has only "My timezone".
	let chosenMode = $state<CalendarTimezoneMode>('trip');
	const timezoneMode = $derived(resolveCollectionTimezoneMode(chosenMode, collection));
	const timezoneModes = $derived(collectionTimezoneModes(collection));
	let selectedEvent = $state<CalendarDisplayEvent | null>(null);
	let showEvent = $state(false);
	// A month's columns are too narrow for names on a phone, which starts with the list of days.
	let view = $state(window.matchMedia('(max-width: 639px)').matches ? 'agenda' : 'dayGridMonth');

	const labels = $derived({
		eventTimezone: $t('collections.event_timezone'),
		localTimezone: $t('collections.local_timezone'),
		tripTimezone: $t('calendar.trip_timezone')
	});
	const events = $derived(
		buildCollectionCalendarEvents(
			collection,
			timezoneMode,
			userTimezone,
			labels,
			(key) => $t(key),
			dateFormat
		)
	);
	const initialDate = $derived(collectionCalendarInitialDate(events, collection));

	function openEvent(event: CalendarDisplayEvent) {
		selectedEvent = event;
		showEvent = true;
	}

	function closeEvent() {
		showEvent = false;
		selectedEvent = null;
	}
</script>

<div class="flex h-full min-h-0 flex-col">
	<section class="card flex h-full min-h-0 flex-col border border-base-300 bg-base-200">
		<div class="card-body flex min-h-0 flex-1 flex-col gap-3 p-3 sm:p-4">
			<div class="flex flex-wrap items-center justify-between gap-2">
				<div class="flex min-w-0 items-center gap-2">
					<CalendarIcon class="icon-tile text-primary" />
					<h3 class="text-lg font-bold">{$t('navbar.calendar')}</h3>
					<span class="badge badge-ghost badge-sm">
						{events.length}
						{$t('collections.events')}
					</span>
				</div>
				<Tabs
					label={$t('navbar.calendar')}
					tabs={[
						{ id: 'dayGridMonth', label: $t('calendar.month'), icon: ViewModule },
						{ id: 'timeGridWeek', label: $t('calendar.week'), icon: ViewWeek },
						{ id: 'agenda', label: $t('calendar.agenda'), icon: ViewAgenda }
					]}
					value={view}
					onChange={(next) => (view = next)}
				/>
				<div class="join">
					{#if timezoneModes.includes('trip')}
						<button
							type="button"
							class="btn join-item btn-xs sm:btn-sm"
							class:btn-active={timezoneMode === 'trip'}
							title={$t('calendar.trip_timezone_desc', {
								values: { timezone: collection.timezone }
							})}
							onclick={() => (chosenMode = 'trip')}
						>
							{$t('calendar.trip_timezone')}
						</button>
					{/if}
					<button
						type="button"
						class="btn join-item btn-xs sm:btn-sm"
						class:btn-active={timezoneMode === 'local'}
						title={userTimezone}
						onclick={() => (chosenMode = 'local')}
					>
						{$t('collections.local_timezone')}
					</button>
				</div>
			</div>

			{#if events.length === 0 && view !== 'agenda'}
				<p class="text-sm text-base-content/70">{$t('collections.no_calendar_events')}</p>
			{/if}

			<div class="collection-calendar min-h-0 flex-1 overflow-y-auto rounded-xl bg-base-100">
				{#if view === 'agenda'}
					<div class="px-3 pb-4 sm:px-5">
						<CalendarAgenda
							{events}
							showCollections={false}
							emptyMessage={$t('collections.no_calendar_events')}
							on:select={(e) => openEvent(e.detail)}
						/>
					</div>
				{:else}
					<CalendarComponent
						{events}
						{view}
						{initialDate}
						height="auto"
						bare={true}
						on:eventClick={(e) => openEvent(e.detail)}
					/>
				{/if}
			</div>
		</div>
	</section>
</div>

<EventDetailsModal
	show={showEvent}
	event={selectedEvent}
	{timezoneMode}
	{userTimezone}
	onClose={closeEvent}
/>

<style>
	.collection-calendar :global(.ec-toolbar) {
		margin-bottom: 0.5rem !important;
		padding: 0.5rem 0.75rem !important;
	}

	.collection-calendar :global(.ec-day-grid .ec-body .ec-day) {
		min-height: 7rem;
	}
</style>
