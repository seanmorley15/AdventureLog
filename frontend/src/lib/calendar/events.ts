import type {
	CalendarApiEvent,
	CalendarDisplayEvent,
	CalendarEventFilters,
	CalendarEventType,
	CalendarTimezoneMode
} from './types';
import { formatAllDayDate } from '#lib/dateUtils.js';
import { isVisitAllDay, isAllDayEntry } from '#lib';
import type { DateFormatPreference } from '#lib/dateFormat.js';
// @ts-ignore luxon types are not bundled in this project
import { DateTime } from 'luxon';
import type {
	Checklist,
	Collection,
	CollectionItineraryItem,
	Location,
	Lodging,
	Note,
	Transportation
} from '#lib/types.js';
import {
	findObject,
	placementRange,
	placementType,
	hasVisitOnPlacementDays
} from '#lib/collections/plan.js';

export const CALENDAR_EVENT_COLORS: Record<CalendarEventType, string> = {
	visit: '#3b82f6',
	location: '#3b82f6',
	transportation: '#f97316',
	lodging: '#8b5cf6',
	collection: '#10b981',
	note: '#6366f1',
	checklist: '#14b8a6',
	stop: '#0ea5e9',
	activity: '#ef4444'
};

export const CALENDAR_EVENT_TYPES: CalendarEventType[] = [
	'visit',
	'stop',
	'activity',
	'transportation',
	'lodging',
	'collection',
	'note',
	'checklist'
];

export function getTransportIcon(type?: string | null): string {
	const normalized = (type || '').toLowerCase();
	if (normalized.includes('flight') || normalized.includes('plane') || normalized.includes('air'))
		return '✈️';
	if (normalized.includes('train') || normalized.includes('rail')) return '🚆';
	if (normalized.includes('bus')) return '🚌';
	if (normalized.includes('motorcycle')) return '🏍️';
	if (normalized.includes('car') || normalized.includes('drive')) return '🚗';
	if (normalized.includes('boat') || normalized.includes('ferry') || normalized.includes('ship'))
		return '🚢';
	return '🛣️';
}

export function getLodgingCalendarEndDate(stay: Lodging): string | null {
	const { check_in, check_out } = stay;
	if (!check_out) return check_in || null;
	if (!check_in) return check_out;

	const checkInDate = new Date(check_in.split('T')[0]);
	const checkOutDate = new Date(check_out.split('T')[0]);
	if (Number.isNaN(checkInDate.getTime()) || Number.isNaN(checkOutDate.getTime())) {
		return check_out;
	}
	if (checkOutDate <= checkInDate) return check_out;

	checkOutDate.setDate(checkOutDate.getDate() - 1);
	return checkOutDate.toISOString().split('T')[0];
}

/** ``end``, or ``start`` when there is no end or it falls before the start. */
function laterOf(start: string, end: string | null | undefined, zone?: string | null): string {
	if (!end) return start;
	const opts = zone ? { zone } : {};
	const startAt = DateTime.fromISO(start, opts);
	const endAt = DateTime.fromISO(end, opts);
	return startAt.isValid && endAt.isValid && endAt < startAt ? start : end;
}

export function buildEventTimes({
	start,
	end,
	timezone,
	endTimezone,
	mode,
	allDay,
	userTimezone,
	timezoneLabelEvent,
	timezoneLabelLocal,
	dateFormat
}: {
	start: string | null;
	end: string | null;
	timezone: string | null | undefined;
	// A journey's arrival zone. In 'event' mode the end is read and shown on that clock.
	endTimezone?: string | null;
	mode: CalendarTimezoneMode;
	allDay: boolean;
	userTimezone: string;
	timezoneLabelEvent: string;
	timezoneLabelLocal: string;
	dateFormat?: DateFormatPreference;
}) {
	if (!start) return null;

	const eventTimezone = timezone || userTimezone;
	const targetTimezone = mode === 'local' ? userTimezone : eventTimezone;
	const eventEndTimezone = endTimezone || eventTimezone;
	const endTargetTimezone = mode === 'local' ? userTimezone : eventEndTimezone;

	if (allDay) {
		const startDate = start.split('T')[0];
		const endDate = (end || start).split('T')[0];
		const endDateObj = new Date(endDate);
		endDateObj.setDate(endDateObj.getDate() + 1);

		return {
			start: startDate,
			end: endDateObj.toISOString().split('T')[0],
			formattedStart: formatAllDayDate(start, dateFormat),
			formattedTime: undefined,
			formattedEnd: formatAllDayDate(end || start, dateFormat),
			timezoneUsed: targetTimezone,
			timezoneLabel:
				mode === 'local'
					? `${timezoneLabelLocal} (${userTimezone})`
					: `${timezoneLabelEvent} (${eventTimezone})`,
			isAllDay: true,
			gridTimeText: undefined
		};
	}

	const startDateTime = DateTime.fromISO(start, { zone: eventTimezone });
	const endDateTime = DateTime.fromISO(end || start, { zone: eventEndTimezone });
	if (!startDateTime.isValid || !endDateTime.isValid) return null;

	const startConverted = startDateTime.setZone(targetTimezone);
	// The grid draws both ends on the start's clock, so the block keeps its true length; the
	// arrival is told on its own clock.
	const endOnGrid = endDateTime.setZone(targetTimezone);
	const endConverted = endDateTime.setZone(endTargetTimezone);

	return {
		start: startConverted.toISO() || start,
		end: endOnGrid.toISO() || end || start,
		formattedStart: startConverted.toFormat('ccc, LLL d • t ZZZZ'),
		formattedTime: startConverted.toFormat('t ZZZZ'),
		formattedEnd: endConverted.toFormat('ccc, LLL d • t ZZZZ'),
		// The block sits on the start's clock; when the end is told on another, the block's label says
		// so instead of the grid's own "start - end" on one clock.
		gridTimeText:
			endTargetTimezone === targetTimezone
				? undefined
				: `${startConverted.toFormat('t')} – ${endConverted.toFormat('t ZZZZ')}`,
		timezoneUsed: targetTimezone,
		timezoneLabel:
			mode === 'local'
				? `${timezoneLabelLocal} (${userTimezone})`
				: `${timezoneLabelEvent} (${eventTimezone})`,
		isAllDay: false
	};
}

export function apiEventToDisplayEvent(
	event: CalendarApiEvent,
	mode: CalendarTimezoneMode,
	userTimezone: string,
	labels: { eventTimezone: string; localTimezone: string },
	dateFormat?: DateFormatPreference
): CalendarDisplayEvent | null {
	const normalizedType = event.type === 'location' ? 'visit' : event.type;
	// The server decides; a timed journey at 00:00 UTC is not all-day.
	const allDay = event.all_day;
	const times = buildEventTimes({
		start: event.start,
		end: event.end,
		timezone: event.timezone,
		endTimezone: event.end_timezone,
		mode,
		allDay,
		userTimezone,
		timezoneLabelEvent: labels.eventTimezone,
		timezoneLabelLocal: labels.localTimezone,
		dateFormat
	});
	if (!times) return null;

	const title = `${event.icon} ${event.title}`.trim();

	return {
		id: event.id,
		start: times.start,
		end: times.end,
		title,
		backgroundColor: event.color || CALENDAR_EVENT_COLORS[normalizedType],
		borderColor: event.color || CALENDAR_EVENT_COLORS[normalizedType],
		extendedProps: {
			type: normalizedType,
			adventureId: normalizedType === 'visit' ? event.resource_id : undefined,
			adventureName: event.title,
			category: event.category,
			icon: event.icon,
			timezone: event.timezone || userTimezone,
			timezoneUsed: times.timezoneUsed,
			timezoneLabel: times.timezoneLabel,
			timezoneMode: mode,
			isAllDay: times.isAllDay,
			formattedStart: times.formattedStart,
			formattedTime: times.formattedTime,
			formattedEnd: times.formattedEnd,
			gridTimeText: times.gridTimeText,
			location: event.location_label,
			description: event.description,
			url: event.url,
			resourceId: event.resource_id,
			collectionId: event.collection_id,
			collectionName: event.collection_name
		}
	};
}

export function apiEventsToDisplayEvents(
	events: CalendarApiEvent[],
	mode: CalendarTimezoneMode,
	userTimezone: string,
	labels: { eventTimezone: string; localTimezone: string },
	dateFormat?: DateFormatPreference
): CalendarDisplayEvent[] {
	return events
		.map((event) => apiEventToDisplayEvent(event, mode, userTimezone, labels, dateFormat))
		.filter((event): event is CalendarDisplayEvent => event !== null);
}

/** A timed ISO string's wall clock without its offset (``Z`` or ``±hh:mm``); a date is unchanged. */
function wallClock(value: string): string {
	return value.includes('T') ? value.replace(/(Z|[+-]\d{2}:?\d{2})$/, '') : value;
}

/**
 * Events as the calendar grid takes them. Each event's times are already on the clock it should
 * be drawn in (the trip's, the event's own or the viewer's). The grid converts any time that has
 * an offset to the device zone, so the offset is dropped and the wall clock is drawn as written.
 */
export function toWallClockEvents(events: CalendarDisplayEvent[]): CalendarDisplayEvent[] {
	return events.map((event) => ({
		...event,
		start: wallClock(event.start),
		end: wallClock(event.end)
	}));
}

/**
 * The day a trip calendar opens on: the first event inside the trip's dates, else the first event,
 * else the trip's start. Each event is read on the clock it is drawn in (its own wall-clock date,
 * ``toWallClockEvents``), not in the device zone, so a Tokyo trip opens on its own January.
 */
export function collectionCalendarInitialDate(
	events: CalendarDisplayEvent[],
	collection: { start_date?: string | null; end_date?: string | null }
): string | null {
	const days = events
		.map((event) => event.start.slice(0, 10))
		.filter((day) => /^\d{4}-\d{2}-\d{2}$/.test(day))
		.sort();
	const first = collection.start_date?.slice(0, 10) || null;
	const last = collection.end_date?.slice(0, 10) || null;
	const inTrip = days.find((day) => (!first || day >= first) && (!last || day <= last));
	return inTrip ?? days[0] ?? first;
}

export function filterCalendarEvents(
	events: CalendarDisplayEvent[],
	filters: CalendarEventFilters
): CalendarDisplayEvent[] {
	const query = filters.search.trim().toLowerCase();
	return events.filter((event) => {
		if (!filters.types.has(event.extendedProps.type)) return false;
		if (!query) return true;
		const props = event.extendedProps;
		return (
			props.adventureName.toLowerCase().includes(query) ||
			(props.location || '').toLowerCase().includes(query) ||
			(props.category || '').toLowerCase().includes(query) ||
			(props.collectionName || '').toLowerCase().includes(query) ||
			(props.description || '').toLowerCase().includes(query)
		);
	});
}

/** An event's first and last day, on the clock it is drawn in. */
function eventDays(event: CalendarDisplayEvent): { first: string; last: string } {
	const first = event.start.slice(0, 10);
	// The grid takes the day after an all-day event as its end.
	const last = event.extendedProps.isAllDay
		? DateTime.fromISO(event.end.slice(0, 10)).minus({ days: 1 }).toISODate() || first
		: event.end.slice(0, 10);
	return { first, last: last < first ? first : last };
}

/** Events with at least one day from `from` to `to`, both included. Without `to`, all that follow. */
export function eventsBetween(
	events: CalendarDisplayEvent[],
	from: string,
	to?: string
): CalendarDisplayEvent[] {
	return events.filter((event) => {
		const { first, last } = eventDays(event);
		return last >= from && (!to || first <= to);
	});
}

/** The event to go to from an empty period: the first one after it, else the last one before it. */
export function nearestEvent(
	events: CalendarDisplayEvent[],
	from: string,
	to: string
): { event: CalendarDisplayEvent; isNext: boolean } | null {
	const byStart = events.toSorted((a, b) => a.start.localeCompare(b.start));
	const next = byStart.find((event) => event.start.slice(0, 10) > to);
	if (next) return { event: next, isNext: true };
	const previous = byStart.findLast((event) => event.start.slice(0, 10) < from);
	return previous ? { event: previous, isNext: false } : null;
}

/** Events by the day they start. With `from`, those already under way are on that day. */
export function groupEventsByDay(
	events: CalendarDisplayEvent[],
	from = ''
): Array<{
	date: string;
	label: string;
	events: CalendarDisplayEvent[];
}> {
	const groups = new Map<string, CalendarDisplayEvent[]>();

	for (const event of events) {
		const start = event.start.split('T')[0];
		const dayKey = start < from ? from : start;
		const existing = groups.get(dayKey) || [];
		existing.push(event);
		groups.set(dayKey, existing);
	}

	return [...groups.entries()]
		.sort(([a], [b]) => a.localeCompare(b))
		.map(([date, dayEvents]) => ({
			date,
			label: DateTime.fromISO(date).toFormat('cccc, LLL d, yyyy'),
			events: dayEvents.sort((a, b) => a.start.localeCompare(b.start))
		}));
}

/**
 * The zone choices a collection calendar offers (#1458): the trip's zone when it has one, and the
 * viewer's. "Event timezone" belongs to the main calendar.
 */
export function collectionTimezoneModes(collection: Pick<Collection, 'timezone'>) {
	return (collection.timezone ? ['trip', 'local'] : ['local']) as CalendarTimezoneMode[];
}

/**
 * The mode a collection calendar draws in. A choice made elsewhere ('event') becomes the trip's
 * zone, and a trip without a zone falls back to the viewer's.
 */
export function resolveCollectionTimezoneMode(
	mode: CalendarTimezoneMode,
	collection: Pick<Collection, 'timezone'>
): CalendarTimezoneMode {
	if (mode === 'local' || !collection.timezone) return 'local';
	return 'trip';
}

export function buildCollectionCalendarEvents(
	collection: Collection,
	mode: CalendarTimezoneMode,
	userTimezone: string,
	labels: { eventTimezone: string; localTimezone: string; tripTimezone?: string },
	translate: (key: string) => string,
	dateFormat?: DateFormatPreference
): CalendarDisplayEvent[] {
	const drawMode = resolveCollectionTimezoneMode(mode, collection);
	if (drawMode !== 'trip') {
		return collectionEvents(collection, 'local', userTimezone, labels, translate, dateFormat);
	}
	// Drawing in the trip's zone is drawing in "my" zone with the trip's zone standing in for mine.
	const tripTimezone = collection.timezone as string;
	const tripLabels = { ...labels, localTimezone: labels.tripTimezone || labels.eventTimezone };
	return collectionEvents(collection, 'local', tripTimezone, tripLabels, translate, dateFormat).map(
		(event) => ({
			...event,
			extendedProps: { ...event.extendedProps, timezoneMode: 'trip' as const }
		})
	);
}

function collectionEvents(
	collection: Collection,
	mode: CalendarTimezoneMode,
	userTimezone: string,
	labels: { eventTimezone: string; localTimezone: string },
	translate: (key: string) => string,
	dateFormat?: DateFormatPreference
): CalendarDisplayEvent[] {
	const events: CalendarDisplayEvent[] = [];

	(collection.locations || []).forEach((loc) => {
		(loc.visits || []).forEach((visit) => {
			if (!visit.start_date) return;
			const times = buildEventTimes({
				start: visit.start_date,
				end: visit.end_date || visit.start_date,
				timezone: visit.timezone,
				mode,
				allDay: isVisitAllDay(visit.start_date, visit.end_date),
				userTimezone,
				timezoneLabelEvent: labels.eventTimezone,
				timezoneLabelLocal: labels.localTimezone,
				dateFormat
			});
			if (!times) return;

			events.push({
				id: `location-${loc.id}-${visit.id}`,
				title: `${loc.category?.icon || '📍'} ${loc.name}`,
				start: times.start,
				end: times.end,
				backgroundColor: CALENDAR_EVENT_COLORS.visit,
				borderColor: CALENDAR_EVENT_COLORS.visit,
				extendedProps: {
					type: 'visit',
					adventureId: loc.id,
					adventureName: loc.name,
					category: loc.category?.display_name || loc.category?.name || 'Adventure',
					icon: loc.category?.icon || '🗺️',
					timezone: visit.timezone || userTimezone,
					timezoneUsed: times.timezoneUsed,
					timezoneLabel: times.timezoneLabel,
					timezoneMode: mode,
					isAllDay: times.isAllDay,
					formattedStart: times.formattedStart,
					formattedEnd: times.formattedEnd,
					formattedTime: times.formattedTime,
					location: loc.location || '',
					description: loc.description || '',
					url: `/locations/${loc.id}`,
					resourceId: loc.id,
					collectionId: collection.id,
					collectionName: collection.name
				}
			});
		});
	});

	(collection.transportations || []).forEach((transportation: Transportation) => {
		if (!transportation.date) return;
		const times = buildEventTimes({
			start: transportation.date,
			end: transportation.end_date || transportation.date,
			timezone: transportation.start_timezone || transportation.end_timezone,
			mode,
			allDay: isAllDayEntry(transportation.date, transportation.start_timezone),
			userTimezone,
			timezoneLabelEvent: labels.eventTimezone,
			timezoneLabelLocal: labels.localTimezone,
			dateFormat
		});
		if (!times) return;

		const route = [transportation.from_location, transportation.to_location]
			.filter(Boolean)
			.join(' → ');

		events.push({
			id: `transport-${transportation.id}`,
			title: `${getTransportIcon(transportation.type)} ${
				transportation.name || transportation.type || translate('adventures.transportation')
			}`,
			start: times.start,
			end: times.end,
			backgroundColor: CALENDAR_EVENT_COLORS.transportation,
			borderColor: CALENDAR_EVENT_COLORS.transportation,
			extendedProps: {
				type: 'transportation',
				adventureName: transportation.name || transportation.type || 'Transportation',
				category: transportation.type || 'Transportation',
				icon: getTransportIcon(transportation.type),
				timezone: transportation.start_timezone || transportation.end_timezone || userTimezone,
				timezoneUsed: times.timezoneUsed,
				timezoneLabel: times.timezoneLabel,
				timezoneMode: mode,
				isAllDay: times.isAllDay,
				formattedStart: times.formattedStart,
				formattedEnd: times.formattedEnd,
				formattedTime: times.formattedTime,
				location: route || transportation.description || '',
				description: transportation.description || '',
				route,
				url: `/transportations/${transportation.id}`,
				resourceId: transportation.id,
				collectionId: collection.id,
				collectionName: collection.name
			}
		});
	});

	(collection.lodging || []).forEach((stay: Lodging) => {
		const start = stay.check_in || stay.check_out;
		if (!start) return;
		// A date-only stay (UTC midnight, no zone) covers its nights; any other runs from
		// check-in to check-out on its own clock, as the server calendar draws it.
		const allDay = !start.includes('T') || isAllDayEntry(start, stay.timezone);
		const end = allDay ? getLodgingCalendarEndDate(stay) : laterOf(start, stay.check_out);
		const times = buildEventTimes({
			start,
			end: end || start,
			timezone: stay.timezone,
			mode,
			allDay,
			userTimezone,
			timezoneLabelEvent: labels.eventTimezone,
			timezoneLabelLocal: labels.localTimezone,
			dateFormat
		});
		if (!times) return;

		events.push({
			id: `lodging-${stay.id}`,
			title: `🏨 ${stay.name}`,
			start: times.start,
			end: times.end,
			backgroundColor: CALENDAR_EVENT_COLORS.lodging,
			borderColor: CALENDAR_EVENT_COLORS.lodging,
			extendedProps: {
				type: 'lodging',
				adventureName: stay.name,
				category: stay.type || 'Lodging',
				icon: '🏨',
				timezone: stay.timezone || userTimezone,
				timezoneUsed: times.timezoneUsed,
				timezoneLabel: times.timezoneLabel,
				timezoneMode: mode,
				isAllDay: times.isAllDay,
				formattedStart: times.formattedStart,
				formattedEnd: times.formattedEnd,
				formattedTime: times.formattedTime,
				checkoutDate: stay.check_out || null,
				location: stay.location || '',
				description: stay.description || '',
				url: `/lodging/${stay.id}`,
				resourceId: stay.id,
				collectionId: collection.id,
				collectionName: collection.name
			}
		});
	});

	const ids = new Set(events.map((event) => event.id));
	for (const item of collection.itinerary || []) {
		const event = itineraryEvent(collection, item, mode, userTimezone, labels, dateFormat);
		if (event && !ids.has(event.id)) {
			ids.add(event.id);
			events.push(event);
		}
	}

	return events.sort((a, b) => a.start.localeCompare(b.start));
}

/**
 * What the trip plan adds to the calendar (#1260), by the same rules as the main calendar:
 * a place planned on a day shows as a stop unless a visit already covers it, dated notes and
 * checklists show on their day, and a stay or journey without dates of its own shows on the
 * days it is planned. Trip-wide, optional and undated placements stay off the calendar.
 */
function itineraryEvent(
	collection: Collection,
	item: CollectionItineraryItem,
	mode: CalendarTimezoneMode,
	userTimezone: string,
	labels: { eventTimezone: string; localTimezone: string },
	dateFormat?: DateFormatPreference
): CalendarDisplayEvent | null {
	if (item.is_global || item.is_optional) return null;
	const range = placementRange(item);
	if (!range) return null;
	const type = placementType(item);
	const obj = findObject(collection, type, item.object_id);
	if (!obj) return null;

	if (type === 'location' && hasVisitOnPlacementDays(collection, item)) return null;
	if (type === 'lodging' && ((obj as Lodging).check_in || (obj as Lodging).check_out)) return null;
	if (type === 'transportation' && (obj as Transportation).date) return null;

	// Stays and journeys are day-long; a planned time belongs to stops, notes and checklists.
	// It is a clock time on the placement's day, in the stop's zone or the trip's (#1431).
	const timed = Boolean(item.start_time) && type !== 'lodging' && type !== 'transportation';
	const timezone = item.timezone || collection.timezone;
	const startAt = timed ? `${range.start}T${item.start_time}` : range.start;
	const endAt = timed
		? item.end_time
			? laterOf(startAt, `${range.end}T${item.end_time}`, timezone)
			: startAt
		: range.end;
	const times = buildEventTimes({
		start: startAt,
		end: endAt,
		timezone: timed ? timezone : null,
		mode,
		allDay: !timed,
		userTimezone,
		timezoneLabelEvent: labels.eventTimezone,
		timezoneLabelLocal: labels.localTimezone,
		dateFormat
	});
	if (!times) return null;

	const shared = {
		timezone: (timed && timezone) || userTimezone,
		timezoneUsed: times.timezoneUsed,
		timezoneLabel: times.timezoneLabel,
		timezoneMode: mode,
		isAllDay: times.isAllDay,
		formattedStart: times.formattedStart,
		formattedEnd: times.formattedEnd,
		formattedTime: times.formattedTime,
		resourceId: String(obj.id),
		collectionId: collection.id,
		collectionName: collection.name
	};
	const event = (
		id: string,
		eventType: CalendarEventType,
		icon: string,
		name: string,
		props: Partial<CalendarDisplayEvent['extendedProps']>
	): CalendarDisplayEvent => ({
		id,
		title: `${icon} ${name}`,
		start: times.start,
		end: times.end,
		backgroundColor: CALENDAR_EVENT_COLORS[eventType],
		borderColor: CALENDAR_EVENT_COLORS[eventType],
		extendedProps: {
			...shared,
			type: eventType,
			adventureName: name,
			category: '',
			icon,
			...props
		}
	});

	switch (type) {
		case 'location': {
			const place = obj as Location;
			const icon = place.category?.icon || '📍';
			return event(`stop-${item.id}`, 'stop', icon, place.name, {
				adventureId: place.id,
				category: place.category?.display_name || place.category?.name || 'Stop',
				location: place.location || '',
				description: place.description || '',
				url: `/locations/${place.id}`
			});
		}
		case 'note': {
			const note = obj as Note;
			return event(`note-${item.id}`, 'note', '📝', note.name, {
				category: 'Note',
				description: note.content || '',
				url: `/collections/${collection.id}`
			});
		}
		case 'checklist': {
			const checklist = obj as Checklist;
			return event(`checklist-${item.id}`, 'checklist', '✅', checklist.name, {
				category: 'Checklist',
				url: `/collections/${collection.id}`
			});
		}
		case 'lodging': {
			const stay = obj as Lodging;
			return event(`lodging-${stay.id}`, 'lodging', '🏨', stay.name, {
				category: stay.type || 'Lodging',
				location: stay.location || '',
				description: stay.description || '',
				url: `/lodging/${stay.id}`
			});
		}
		case 'transportation': {
			const journey = obj as Transportation;
			const name = journey.name || journey.type || 'Transportation';
			const icon = getTransportIcon(journey.type);
			return event(`transport-${journey.id}`, 'transportation', icon, name, {
				category: journey.type || 'Transportation',
				location: [journey.from_location, journey.to_location].filter(Boolean).join(' → '),
				description: journey.description || '',
				url: `/transportations/${journey.id}`
			});
		}
		default:
			return null;
	}
}

export function formatCalendarRange(start: Date, end: Date): { start: string; end: string } {
	const startDt = DateTime.fromJSDate(start).startOf('day');
	const endDt = DateTime.fromJSDate(end).endOf('day');
	return {
		start: startDt.toISODate() || '',
		end: endDt.toISODate() || ''
	};
}
