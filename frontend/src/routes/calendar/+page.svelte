<script lang="ts">
	import { run } from 'svelte/legacy';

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
	import Tabs from '#lib/components/shared/Tabs.svelte';
	import CalendarIcon from '~icons/mdi/calendar';
	import ClockOutline from '~icons/mdi/clock-outline';
	import CalendarClock from '~icons/mdi/calendar-clock';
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
		computeCalendarStats,
		filterCalendarEvents,
		formatCalendarRange
	} from '#lib/calendar/events.js';
	import { dateFormatFromUser } from '#lib/dateFormat.js';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const userTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const dateFormat = $derived(dateFormatFromUser(data.user));

	let apiEvents: CalendarApiEvent[] = $state<CalendarApiEvent[]>([]);
	let displayEvents: CalendarDisplayEvent[] = $state([]);
	let filteredEvents: CalendarDisplayEvent[] = $state([]);
	let loadError = $state<string | null>(null);

	$effect.pre(() => {
		apiEvents = (data.props.initialEvents || []) as CalendarApiEvent[];
		loadError = data.props.loadError;
	});
	let isLoading = $state(false);
	let isDownloadingIcs = $state(false);

	let selectedEvent: CalendarDisplayEvent | null = $state(null);
	let showEventModal = $state(false);

	let searchFilter = $state('');
	let timezoneMode: 'event' | 'local' = $state('event');
	let activeTypes = $state(new Set<CalendarEventType>(CALENDAR_EVENT_TYPES));
	let viewMode: CalendarViewMode = $state('dayGridMonth');
	let calendarView = $state('dayGridMonth');
	let fetchedRanges = new Set<string>();

	let timezoneLabels = $derived({
		eventTimezone: $t('calendar.event timezone'),
		localTimezone: $t('calendar.your timezone')
	});

	run(() => {
		displayEvents = apiEventsToDisplayEvents(
			apiEvents,
			timezoneMode,
			userTimezone,
			timezoneLabels,
			dateFormat
		);
	});

	run(() => {
		filteredEvents = filterCalendarEvents(displayEvents, {
			search: searchFilter,
			types: activeTypes
		});
	});

	let stats = $derived(computeCalendarStats(displayEvents));

	let agendaEvents = $derived(
		filteredEvents.filter((event) => {
			const day = event.start.split('T')[0];
			return day >= getLocalDateString(new Date());
		})
	);

	let filterCount = $derived(
		(searchFilter.trim() ? 1 : 0) + (activeTypes.size !== CALENDAR_EVENT_TYPES.length ? 1 : 0)
	);

	function handleEventClick(event: CalendarDisplayEvent) {
		selectedEvent = event;
		showEventModal = true;
	}

	function closeModal() {
		showEventModal = false;
		selectedEvent = null;
	}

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
		viewMode = mode;
		if (mode === 'agenda') return;
		calendarView = mode;
	}

	async function fetchEventsForRange(start: Date, end: Date) {
		const range = formatCalendarRange(start, end);
		const key = `${range.start}:${range.end}`;
		if (fetchedRanges.has(key)) return;

		isLoading = true;
		try {
			const response = await fetch(`/api/calendar/events/?start=${range.start}&end=${range.end}`);
			if (!response.ok) throw new Error('Failed to load calendar events');
			const payload = await response.json();
			const incoming = (payload.events || []) as CalendarApiEvent[];
			const merged = new Map(apiEvents.map((event) => [event.id, event]));
			for (const event of incoming) merged.set(event.id, event);
			apiEvents = [...merged.values()].sort((a, b) => a.start.localeCompare(b.start));
			fetchedRanges.add(key);
			loadError = null;
		} catch {
			loadError = 'calendar.load_error';
			addToast('error', $t('calendar.load_error'));
		} finally {
			isLoading = false;
		}
	}

	async function handleDatesSet(detail: { start: Date; end: Date }) {
		await fetchEventsForRange(detail.start, detail.end);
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
		const now = new Date();
		const start = new Date(now.getFullYear(), now.getMonth() - 2, 1);
		const end = new Date(now.getFullYear(), now.getMonth() + 5, 0);
		fetchEventsForRange(start, end);
	});
</script>

<svelte:head>
	<meta name="description" content="View your travel calendar and upcoming adventures." />
</svelte:head>

<ListPage
	title={$t('navbar.calendar')}
	icon={CalendarIcon}
	subtitle={$t('calendar.event_count', { values: { count: filteredEvents.length } })}
	stats={[
		{
			label: $t('calendar.upcoming'),
			value: stats.upcoming,
			icon: ClockOutline,
			tone: 'text-secondary'
		},
		{
			label: $t('calendar.this_month'),
			value: stats.thisMonth,
			icon: CalendarClock,
			tone: 'text-primary'
		}
	]}
	{filters}
	{filterCount}
	resultCount={filteredEvents.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		{#if isLoading}<span class="loading loading-spinner loading-sm"></span>{/if}
		<button
			type="button"
			class="btn btn-square btn-ghost btn-sm"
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
			value={viewMode}
			onChange={(mode) => setViewMode(mode as CalendarViewMode)}
		/>
	{/snippet}

	{#if loadError}
		<div class="alert alert-warning mb-4">
			<span>{$t(loadError)}</span>
		</div>
	{/if}

	<div class="rounded-box border border-base-300 bg-base-100 shadow-md">
		<div class="sm:p-2">
			{#if viewMode === 'agenda'}
				<div class="p-4 sm:p-6">
					<h2 class="mb-2 text-lg font-bold">{$t('calendar.upcoming_agenda')}</h2>
					<CalendarAgenda
						events={agendaEvents.slice(0, 50)}
						emptyMessage={$t('calendar.no_upcoming_events')}
						on:select={(e) => handleEventClick(e.detail)}
					/>
				</div>
			{:else}
				<CalendarComponent
					events={filteredEvents}
					view={calendarView}
					height="calc(100dvh - 18rem)"
					bare={true}
					on:eventClick={(e) => handleEventClick(e.detail)}
					on:datesSet={(e) => handleDatesSet(e.detail)}
				/>
			{/if}
		</div>
	</div>
</ListPage>

{#snippet filters()}
	<CalendarFilters
		bind:search={searchFilter}
		bind:timezoneMode
		{activeTypes}
		counts={stats.byType}
		onToggleType={toggleType}
	/>
{/snippet}

<EventDetailsModal
	show={showEventModal}
	event={selectedEvent}
	{timezoneMode}
	{userTimezone}
	onClose={closeModal}
/>
