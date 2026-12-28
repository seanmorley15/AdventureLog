<script lang="ts">
	import type { PageData } from './$types';
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import { addToast } from '#lib/toasts.js';
	import { getLocalDateString } from '#lib/index.js';
	import ViewAgenda from '~icons/mdi/view-agenda';
	import ViewModule from '~icons/mdi/view-module';
	import ViewWeek from '~icons/mdi/view-week';
	import CalendarComponent from '#lib/components/calendar/Calendar.svelte';
	import CalendarAgenda from '#lib/components/calendar/CalendarAgenda.svelte';
	import CalendarFilters from '#lib/components/calendar/CalendarFilters.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import ShowMore, { ROWS } from '#lib/components/shared/ShowMore.svelte';
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import CalendarIcon from '~icons/mdi/calendar';
	import ArrowRight from '~icons/mdi/arrow-right';
	import DownloadIcon from '~icons/mdi/calendar-export';
	import EventDetailsModal from '#lib/components/calendar/EventDetailsModal.svelte';
	import type {
		CalendarApiEvent,
		CalendarDisplayEvent,
		CalendarEventType,
		CalendarViewMode
	} from '#lib/calendar/types.js';
	import {
		apiEventsToDisplayEvents,
		CALENDAR_EVENT_TYPES,
		eventsBetween,
		filterCalendarEvents,
		formatCalendarRange,
		nearestEvent
	} from '#lib/calendar/events.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const userTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const dateFormat = $derived(dateFormatFromUser(data.user));

	const VIEW_KEY = 'calendar-view';
	const today = getLocalDateString(new Date());

	// Everything from `loadedFrom` on is here; earlier months are added as they are opened.
	let apiEvents = $derived((data.props.initialEvents || []) as CalendarApiEvent[]);
	let loadedFrom = $derived(data.props.failed ? null : data.props.loadedFrom);
	let loadFailed = $derived(data.props.failed);
	let isLoading = $state(false);
	let isDownloadingIcs = $state(false);

	let selectedEvent: CalendarDisplayEvent | null = $state(null);

	let searchFilter = $state('');
	let timezoneMode: 'event' | 'local' = $state('event');
	let activeTypes = $state(new Set<CalendarEventType>(CALENDAR_EVENT_TYPES));
	/** Known once the page runs in the browser, which has the screen's width and the last choice. */
	let viewMode: CalendarViewMode | null = $state(null);
	let agendaLimit = $state(ROWS);

	let grid: CalendarComponent | null = $state(null);
	/** The month or week on screen, first to last day. */
	let period = $state<{ from: string; to: string; title: string } | null>(null);
	/** The day the grid opens on when it comes back from the agenda. */
	let openOn: string | null = $state(null);

	const displayEvents = $derived(
		apiEventsToDisplayEvents(
			apiEvents,
			timezoneMode,
			userTimezone,
			{
				eventTimezone: $t('calendar.event timezone'),
				localTimezone: $t('calendar.your timezone')
			},
			dateFormat
		)
	);
	const filteredEvents = $derived(
		filterCalendarEvents(displayEvents, { search: searchFilter, types: activeTypes })
	);

	/** Of some events, those the open view shows: from today on, or in the month or week. */
	function inView(events: CalendarDisplayEvent[]) {
		if (viewMode === 'agenda' || !period) return eventsBetween(events, today);
		return eventsBetween(events, period.from, period.to);
	}
	const shownEvents = $derived(inView(filteredEvents));
	const typeCounts = $derived.by(() => {
		const counts: Partial<Record<CalendarEventType, number>> = {};
		for (const { extendedProps } of inView(displayEvents)) {
			counts[extendedProps.type] = (counts[extendedProps.type] ?? 0) + 1;
		}
		return counts;
	});
	const nearest = $derived(
		viewMode !== 'agenda' && period && shownEvents.length === 0
			? nearestEvent(filteredEvents, period.from, period.to)
			: null
	);

	let filterCount = $derived(
		(searchFilter.trim() ? 1 : 0) + (activeTypes.size !== CALENDAR_EVENT_TYPES.length ? 1 : 0)
	);

	function toggleType(type: CalendarEventType) {
		const next = new Set(activeTypes);
		if (next.has(type)) {
			if (next.size > 1) next.delete(type);
		} else {
			next.add(type);
		}
		activeTypes = next;
	}

	function clearFilters() {
		searchFilter = '';
		activeTypes = new Set(CALENDAR_EVENT_TYPES);
	}

	function setViewMode(mode: CalendarViewMode) {
		if (mode === 'agenda') openOn = period?.from ?? null;
		viewMode = mode;
		agendaLimit = ROWS;
		try {
			localStorage.setItem(VIEW_KEY, mode);
		} catch {
			// Not remembered, then.
		}
	}

	/** Load what is missing from `from` on. */
	async function loadFrom(from: string) {
		if (isLoading || (loadedFrom && from >= loadedFrom)) return;
		isLoading = true;
		try {
			const range = new URLSearchParams({ start: from });
			if (loadedFrom) range.set('end', loadedFrom);
			const response = await fetch(`/api/calendar/events/?${range}`);
			if (!response.ok) throw new Error();
			const { events = [] } = (await response.json()) as { events?: CalendarApiEvent[] };
			const merged = new Map([...apiEvents, ...events].map((event) => [event.id, event]));
			apiEvents = [...merged.values()].sort((a, b) => a.start.localeCompare(b.start));
			loadedFrom = from;
			loadFailed = false;
		} catch {
			loadFailed = true;
		} finally {
			isLoading = false;
		}
		// Moved further back while this was loading.
		if (!loadFailed && period && loadedFrom && period.from < loadedFrom)
			await loadFrom(gridFrom ?? period.from);
	}

	/** The first day the grid draws, also when it belongs to the month before. */
	let gridFrom: string | null = null;

	function handleDatesSet(detail: { start: Date; end: Date; from: Date; to: Date; title: string }) {
		const lastDay = new Date(detail.to);
		lastDay.setDate(lastDay.getDate() - 1);
		const { start: from, end: to } = formatCalendarRange(detail.from, lastDay);
		period = { from, to, title: detail.title };
		gridFrom = formatCalendarRange(detail.start, detail.end).start;
		void loadFrom(gridFrom);
	}

	function retry() {
		const start = data.props.loadedFrom;
		void loadFrom(gridFrom && gridFrom < start ? gridFrom : start);
	}

	async function downloadIcs() {
		if (isDownloadingIcs) return;
		isDownloadingIcs = true;
		try {
			const response = await fetch('/api/calendar/ics/');
			if (!response.ok) throw new Error('Unable to generate calendar');
			const blob = await response.blob();
			const url = URL.createObjectURL(blob);
			const link = document.createElement('a');
			link.href = url;
			link.download = 'adventurelog.ics';
			link.click();
			URL.revokeObjectURL(url);
			addToast('success', $t('calendar.export_success'));
		} catch {
			addToast('error', $t('calendar.export_error'));
		} finally {
			isDownloadingIcs = false;
		}
	}

	onMount(() => {
		let saved: string | null = null;
		try {
			saved = localStorage.getItem(VIEW_KEY);
		} catch {
			// Nothing remembered.
		}
		// A month's columns are too narrow for names on a phone, which starts with the list of days.
		viewMode =
			(['dayGridMonth', 'timeGridWeek', 'agenda'] as const).find((id) => id === saved) ??
			(window.matchMedia('(max-width: 639px)').matches ? 'agenda' : 'dayGridMonth');
	});
</script>

<svelte:head>
	<meta name="description" content="View your travel calendar and upcoming adventures." />
</svelte:head>

{#snippet start()}
	<a href="/collections?new=1" class="btn btn-sm btn-primary">
		{$t('dashboard.step_collection')}
	</a>
{/snippet}

<ListPage
	title={$t('navbar.calendar')}
	icon={CalendarIcon}
	subtitle={$t('calendar.count_upcoming', {
		values: { count: eventsBetween(filteredEvents, today).length }
	})}
	{filters}
	{filterCount}
	resultCount={shownEvents.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		<button
			type="button"
			class="btn btn-square bg-base-100 btn-outline btn-sm"
			aria-label={$t('adventures.download_calendar')}
			title={$t('adventures.download_calendar')}
			onclick={downloadIcs}
			disabled={isDownloadingIcs}
		>
			{#if isDownloadingIcs}
				<span class="loading loading-spinner loading-sm"></span>
			{:else}
				<DownloadIcon class="h-5 w-5" />
			{/if}
		</button>
	{/snippet}
	{#snippet controls()}
		<Tabs
			label={$t('navbar.calendar')}
			tabs={[
				{ id: 'dayGridMonth', label: $t('calendar.month'), icon: ViewModule },
				{ id: 'timeGridWeek', label: $t('calendar.week'), icon: ViewWeek },
				{ id: 'agenda', label: $t('calendar.agenda'), icon: ViewAgenda }
			]}
			value={viewMode ?? ''}
			onChange={(mode) => setViewMode(mode as CalendarViewMode)}
		/>
	{/snippet}

	{#if loadFailed}
		<div role="alert" class="mb-4 alert alert-warning">
			<span>{$t('calendar.load_error')}</span>
			<button type="button" class="btn btn-sm" disabled={isLoading} onclick={retry}>
				{$t('worldtravel.try_again')}
			</button>
		</div>
	{/if}

	<div
		class="calendar-page relative min-h-96 rounded-box border border-base-300 bg-base-100 shadow-md sm:p-2"
	>
		{#if viewMode === 'agenda'}
			<div class="p-4 sm:p-6">
				<h2 class="mb-2 text-lg font-bold">{$t('calendar.upcoming_agenda')}</h2>
				<CalendarAgenda
					events={shownEvents.slice(0, agendaLimit)}
					from={today}
					emptyMessage={filterCount > 0
						? $t('calendar.no_upcoming_events')
						: $t('calendar.nothing_upcoming')}
					on:select={(e) => (selectedEvent = e.detail)}
				/>
				{#if shownEvents.length === 0 && filterCount === 0 && !isLoading && !loadFailed}
					<div class="text-center">{@render start()}</div>
				{/if}
				<ShowMore bind:limit={agendaLimit} total={shownEvents.length} />
			</div>
		{:else if viewMode}
			{#if period && shownEvents.length === 0 && !isLoading && !loadFailed}
				<!-- Over the empty grid, so the arrows stay put while going through the months. -->
				<div
					class="absolute top-1/2 left-1/2 z-10 flex w-max max-w-[calc(100%-2rem)] -translate-x-1/2 flex-col items-center gap-3 rounded-box border border-base-300 bg-base-100 px-6 py-4 text-center shadow-lg"
					role="status"
				>
					<span class="font-semibold"
						>{$t('calendar.nothing_in', { values: { period: period.title } })}</span
					>
					{#if nearest}
						{@const day = nearest.event.start.slice(0, 10)}
						<button
							type="button"
							class="btn h-auto min-h-8 py-1.5 btn-sm btn-primary"
							onclick={() => grid?.goTo(day)}
						>
							{$t(nearest.isNext ? 'calendar.next_event' : 'calendar.last_event', {
								values: {
									name: nearest.event.extendedProps.adventureName,
									date: formatDisplayDate(day, dateFormat)
								}
							})}
							<ArrowRight class={['h-4 w-4 shrink-0', !nearest.isNext && 'rotate-180']} />
						</button>
					{:else if filterCount === 0}
						{@render start()}
					{/if}
				</div>
			{/if}
			<CalendarComponent
				bind:this={grid}
				events={filteredEvents}
				view={viewMode}
				initialDate={openOn}
				height={viewMode === 'dayGridMonth' ? 'auto' : 'calc(100dvh - 18rem)'}
				bare={true}
				on:eventClick={(e) => (selectedEvent = e.detail)}
				on:datesSet={(e) => handleDatesSet(e.detail)}
			/>
		{/if}
		{#if isLoading || !viewMode}
			<div
				class="pointer-events-none absolute inset-0 z-10 grid place-items-center rounded-box bg-base-100/60"
			>
				<span class="loading loading-lg loading-spinner text-primary"></span>
			</div>
		{/if}
	</div>
</ListPage>

{#snippet filters()}
	<CalendarFilters
		bind:search={searchFilter}
		bind:timezoneMode
		{activeTypes}
		counts={typeCounts}
		onToggleType={toggleType}
	/>
{/snippet}

<EventDetailsModal
	show={selectedEvent !== null}
	event={selectedEvent}
	{timezoneMode}
	{userTimezone}
	onClose={() => (selectedEvent = null)}
/>

<style>
	/* Five weeks fill the screen, and a week with more events grows. */
	.calendar-page :global(.ec-day-grid .ec-body .ec-day) {
		min-height: max(4.5rem, calc((100dvh - 24rem) / 5));
	}

	/* The arrows and the month's name stay in reach in a long month: below the navbar, and on wide
	   screens below the page header, which sticks there too. */
	.calendar-page :global(.ec-toolbar) {
		position: sticky;
		top: var(--navbar-height);
		z-index: 5;
	}
	@media (width >= 64rem) {
		.calendar-page :global(.ec-toolbar) {
			top: calc(var(--navbar-height) + var(--page-header-height));
		}
	}
</style>
