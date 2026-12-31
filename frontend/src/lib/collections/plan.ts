import { DateTime } from 'luxon';
import { apiErrorMessage } from '#lib/api/index.js';
import { isAllDayEntry } from '#lib';
import { defaultTimezone, isKnownTimezone, localTimeZone } from '#lib/dateUtils.js';
import { visitHasStarted, visitLocalDates } from '#lib/visit-dates.js';
import type {
	Checklist,
	Collection,
	CollectionItineraryDay,
	CollectionItineraryItem,
	Location,
	Lodging,
	Note,
	Transportation,
	TripVisit,
	Visit
} from '#lib/types.js';

export type PlanObjectType = 'location' | 'lodging' | 'transportation' | 'note' | 'checklist';
export type PlanObject = Location | Lodging | Transportation | Note | Checklist;

/** One planner row. `item` is null for a linked object that has no placement yet. */
export type PlanRow = {
	id: string;
	item: CollectionItineraryItem | null;
	type: PlanObjectType | null;
	objectId: string;
	object: PlanObject | null;
};

/**
 * The collection owner, the place owner, or the person who added the place may take it out of a
 * collection; the one who added it must still be an editor there. Anyone else can still remove it
 * from the plan.
 */
export function canUnlinkPlace(
	collection: Pick<Collection, 'user' | 'collaborators' | 'audience'> | null | undefined,
	row: Pick<PlanRow, 'object'>,
	currentUserUuid: string | null | undefined
): boolean {
	if (!currentUserUuid) return false;
	const place = row.object as Location | null;
	if (collection?.user === currentUserUuid || place?.user?.uuid === currentUserUuid) return true;
	if (!place?.created_by_you) return false;
	const member = collection?.collaborators?.find((person) => person.uuid === currentUserUuid);
	const role = member ? member.role : collection?.audience?.role;
	return role === 'editor';
}

/** How far "Remove…" may take a row: off its day, out of the collection, or deleted for good. */
export type RemoveChoice = 'day' | 'collection' | 'delete';

export function removeChoices(
	collection: Parameters<typeof canUnlinkPlace>[0],
	row: Pick<PlanRow, 'type' | 'object' | 'item'>,
	currentUserUuid: string | null | undefined
): RemoveChoice[] {
	const place = row.type === 'location';
	const choices: RemoveChoice[] = [];
	if (row.item?.day_index) choices.push('day');
	if (place && canUnlinkPlace(collection, row, currentUserUuid)) choices.push('collection');
	const mayDelete = place ? (row.object as Location | null)?.can_delete : currentUserUuid;
	if (row.object && mayDelete) choices.push('delete');
	return choices;
}

export type LogVisitResult = 'ok' | 'date_required' | 'error';

/**
 * A visit's rating (0–5, null to clear), note and cost (null to clear), as Mark visited and a visited
 * row send them.
 */
export type VisitDetails = {
	rating?: number | null;
	notes?: string;
	cost?: number | null;
	cost_currency?: string | null;
};

export type PlacementPayload = {
	day_index: number | null;
	is_global: boolean;
	/** The end the user chose; left out (undefined), a booking keeps its own length. */
	span_end_index?: number | null;
	is_optional: boolean;
	start_time: string | null;
	end_time: string | null;
	/** Where in the day's list the stop goes, when the user chose (Move to day); else it keeps or appends. */
	position?: 'first' | 'last' | null;
};

export const SPAN_TYPES: PlanObjectType[] = ['lodging', 'transportation', 'location'];
export const GLOBAL_TYPES: PlanObjectType[] = ['note', 'checklist'];

const TYPE_ALIASES: Record<string, PlanObjectType> = {
	visit: 'location',
	location: 'location',
	lodging: 'lodging',
	transportation: 'transportation',
	note: 'note',
	checklist: 'checklist'
};

function isTypeName(value: unknown): value is string {
	return typeof value === 'string' && value.length > 0 && !/^\d+$/.test(value);
}

export function placementType(item: CollectionItineraryItem): PlanObjectType | null {
	const raw = [item.content_type, item.object_name, item.item?.type].find(isTypeName) || '';
	return TYPE_ALIASES[raw] ?? null;
}

export function objectsOfType(collection: Collection, type: PlanObjectType): PlanObject[] {
	switch (type) {
		case 'location':
			return collection.locations ?? [];
		case 'lodging':
			return collection.lodging ?? [];
		case 'transportation':
			return collection.transportations ?? [];
		case 'note':
			return collection.notes ?? [];
		case 'checklist':
			return collection.checklists ?? [];
	}
}

export function findObject(
	collection: Collection,
	type: PlanObjectType | null,
	id: string
): PlanObject | null {
	if (!type) return null;
	return objectsOfType(collection, type).find((obj) => String(obj.id) === String(id)) ?? null;
}

export function indexedDays(collection: Collection): CollectionItineraryDay[] {
	return (collection.itinerary_days ?? [])
		.filter((day) => day.index != null)
		.sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
}

/**
 * Today's date (YYYY-MM-DD) where the trip happens: in the trip's time zone when it has one,
 * otherwise on this device.
 */
export function tripToday(timezone: string | null | undefined, now: Date = new Date()): string {
	const zoned = DateTime.fromJSDate(now, { zone: defaultTimezone({ timezone }) });
	return (zoned.isValid ? zoned : DateTime.fromJSDate(now)).toISODate()!;
}

/**
 * The last day (YYYY-MM-DD) that can be marked visited: the later of today in the trip's zone and
 * today on this device, so a traveler ahead of the trip's zone can mark today's stop. The server
 * accepts the same days when the planner sends the device zone as `timezone`. With no trip zone
 * it is the device's today.
 *
 * The server ignores a device zone it does not know, so then the device's date opens no day: it is
 * the trip's today, or UTC's without a trip zone.
 */
export function markableToday(
	tripZone: string | null | undefined,
	now: Date = new Date(),
	deviceZone: string = localTimeZone()
): string {
	const trip = tripZone ? tripToday(tripZone, now) : null;
	if (!isKnownTimezone(deviceZone)) {
		return trip ?? DateTime.fromJSDate(now, { zone: 'UTC' }).toISODate()!;
	}
	const zoned = DateTime.fromJSDate(now, { zone: deviceZone });
	const device = (zoned.isValid ? zoned : DateTime.fromJSDate(now)).toISODate()!;
	return trip && trip > device ? trip : device;
}

/**
 * The zone a new visit from the visit form sends as its own, and the last day (YYYY-MM-DD) it may
 * record. An all-day visit whose zone was left on the form's default sends none: the server then
 * picks it from the device's zone (as Mark visited does), so the last day is ``markableToday``. A
 * zone the user picked, or a timed visit's, is the visit's: it is sent, and the last day is today
 * there, so the form never offers a day the server refuses. The form's default can be this device's
 * own zone, which the server may not know: that one is never sent as the visit's.
 */
export function visitFormZone({
	pickedZone,
	defaultZone,
	allDay,
	tripZone,
	now = new Date(),
	deviceZone = localTimeZone()
}: {
	pickedZone: string | null | undefined;
	defaultZone: string;
	allDay: boolean;
	tripZone: string | null | undefined;
	now?: Date;
	deviceZone?: string;
}): { timezone: string | null; lastDay: string } {
	const unknownDevice = pickedZone === deviceZone && !isKnownTimezone(pickedZone);
	const sendsZone =
		Boolean(pickedZone) && !unknownDevice && !(allDay && pickedZone === defaultZone);
	if (!sendsZone || !pickedZone) {
		return { timezone: null, lastDay: markableToday(tripZone, now, deviceZone) };
	}
	const zoned = DateTime.fromJSDate(now, { zone: pickedZone });
	return {
		timezone: pickedZone,
		lastDay: (zoned.isValid ? zoned : DateTime.fromJSDate(now, { zone: 'UTC' })).toISODate()!
	};
}

/**
 * Which day of the trip it is right now ("Day 2 of 4"), counted in the trip's time zone.
 * Null before the trip starts, after it ends, or when it has no dates.
 */
export function tripDayOf(
	collection: Pick<Collection, 'start_date' | 'end_date' | 'timezone'>,
	now: Date = new Date()
): { day: number; total: number } | null {
	const start = dateOnly(collection.start_date);
	const end = dateOnly(collection.end_date);
	if (!start || !end) return null;
	const today = tripToday(collection.timezone, now);
	const day = daysBetween(start, today) + 1;
	const total = daysBetween(start, end) + 1;
	return day >= 1 && day <= total ? { day, total } : null;
}

/**
 * The day a new item defaults to: today's day while the trip is in progress, so adding mid-trip
 * lands on today. Null (Ideas) before or after the trip, or when it has no dates.
 */
export function defaultPlanDay(
	collection: Pick<Collection, 'start_date' | 'end_date' | 'timezone'>,
	now: Date = new Date()
): number | null {
	return tripDayOf(collection, now)?.day ?? null;
}

/**
 * Where "Directions" on a plan row leads, in the platform's own map (Apple Maps on Apple devices,
 * Google Maps elsewhere): a location's or lodging's own point, a transport's destination. Null for
 * notes, checklists, and anything without coordinates.
 */
export function directionsUrl(
	type: PlanObjectType | null,
	object: PlanObject | null | undefined,
	apple: boolean
): string | null {
	if (!object) return null;
	// The API may send coordinates as strings.
	let point: unknown[];
	if (type === 'transportation') {
		const transport = object as Transportation;
		point = [transport.destination_latitude, transport.destination_longitude];
	} else if (type === 'location' || type === 'lodging') {
		point = [(object as Location | Lodging).latitude, (object as Location | Lodging).longitude];
	} else {
		return null;
	}
	if (point.some((value) => value == null || value === '')) return null;
	const [latitude, longitude] = point.map(Number);
	if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null;
	const destination = `${latitude},${longitude}`;
	return apple
		? `https://maps.apple.com/?daddr=${destination}`
		: `https://www.google.com/maps/dir/?api=1&destination=${destination}`;
}

/**
 * The day the planner opens on (#1346): `?day=N` (the day's number), else `?date=YYYY-MM-DD`,
 * else today while the trip is on. A link to a day that does not exist falls back to today.
 * Null leaves the planner at the top.
 */
export function initialPlanDay(
	days: CollectionItineraryDay[],
	params: Pick<URLSearchParams, 'get'>,
	today: string
): number | null {
	const requested = Number(params.get('day'));
	const byNumber = Number.isInteger(requested)
		? days.find((day) => day.index === requested)
		: undefined;
	const requestedDate = params.get('date');
	const byDate = requestedDate ? days.find((day) => day.date === requestedDate) : undefined;
	const current = days.find((day) => day.date === today);
	return (byNumber ?? byDate ?? current)?.index ?? null;
}

/**
 * A shareable link to one day of the trip: the itinerary (or the read view, when that is where
 * the link was copied) scrolled to `?day=N`. Keeps an unlisted story's `?s=` secret and drops
 * everything else, such as a guest token.
 */
export function dayLink(
	current: Pick<URL, 'origin' | 'pathname'> & { searchParams: Pick<URLSearchParams, 'get'> },
	dayIndex: number
): string {
	const link = new URL(current.pathname, current.origin);
	link.searchParams.set('view', current.searchParams.get('view') === 'read' ? 'read' : 'itinerary');
	const secret = current.searchParams.get('s');
	if (secret) link.searchParams.set('s', secret);
	link.searchParams.set('day', String(dayIndex));
	return link.toString();
}

/** Every trip is planned by days. Folders are not. */
export function showsDayPlanner(collection: Collection): boolean {
	return collection.type === 'trip';
}

export type PlanPin = {
	type: PlanObjectType;
	objectId: string;
	dayIndex: number | null;
	spanEnd: number | null;
	optional: boolean;
	ideas: boolean;
	/** The stop was marked visited and you went (see ``visitStatus``). */
	visited: boolean;
	/** The stop was marked visited, but you were not on the visit. */
	visitedByOthers: boolean;
	visitId: string | null;
};

const PIN_TYPES = new Set<PlanObjectType>(['location', 'lodging', 'transportation']);

export const DAY_PIN_COLORS = [
	'#0ea5e9',
	'#10b981',
	'#f59e0b',
	'#8b5cf6',
	'#f43f5e',
	'#06b6d4',
	'#f97316',
	'#6366f1'
];

export function dayPinColor(index: number): string {
	return DAY_PIN_COLORS[(Math.max(index, 1) - 1) % DAY_PIN_COLORS.length];
}

export function pinCoversDay(pin: PlanPin, day: number): boolean {
	if (pin.dayIndex == null) return false;
	const end = pin.spanEnd ?? pin.dayIndex;
	return pin.dayIndex <= day && day <= end;
}

/**
 * How a stop's visit reads for you, as the server worked it out (``you_went``): ``visited`` when you
 * went, ``visited_by_others`` when others did, null when the stop was not marked visited.
 */
export function visitStatus(
	visit: Pick<Visit, 'you_went'> | null | undefined
): 'visited' | 'visited_by_others' | null {
	if (!visit) return null;
	return visit.you_went ? 'visited' : 'visited_by_others';
}

/**
 * What "visited" means on a trip page, for one of its locations: a visit of this trip there counts
 * for someone on it (``anyone``), and whether that includes you (``you``, which only changes the
 * wording). From the server's ``trip_visit`` (``trip_visits_q`` and ``counts_for``); null off a trip,
 * where the payload carries none.
 */
export type TripVisitState = {
	you: boolean;
	anyone: boolean;
	/** The other people it counts for, by name, for "Visited by …". */
	others: TripVisit['others'];
	/** The first local date of each counted visit of the trip here, in order. */
	dates: string[];
	/** The ids of those visits: the trip's visits here, for per-visit numbers such as Stats. */
	visitIds: string[];
};

export function tripVisitState(
	location: Pick<Location, 'trip_visit'> | null | undefined
): TripVisitState | null {
	const state = location?.trip_visit;
	if (!state) return null;
	const others = state.others ?? [];
	const dates = state.dates ?? [];
	const visitIds = state.visit_ids ?? [];
	return {
		you: Boolean(state.you),
		anyone: Boolean(state.you) || others.length > 0 || dates.length > 0 || visitIds.length > 0,
		others,
		dates,
		visitIds
	};
}

/**
 * A location's status in words: "Visited" when you went (on a trip, on one of its visits), "Visited
 * by {names}" when only others on the trip did, else "Not visited". ``t`` is svelte-i18n's ``$t``.
 */
export function locationVisitLabel(
	location: Pick<Location, 'trip_visit' | 'is_visited'>,
	t: (key: string, options?: { values: Record<string, string> }) => string
): string {
	const trip = tripVisitState(location);
	if (trip ? trip.you : location.is_visited) return t('adventures.visited');
	if (!trip?.anyone) return t('adventures.not_visited');
	const names = trip.others.map((person) => person.name).join(', ');
	return names
		? t('itinerary.visited_by', { values: { names } })
		: t('itinerary.visited_by_others');
}

/**
 * A stop's badge: ``visited`` when the trip's visits here include you, else ``visited_by_others``.
 * Without a ``trip_visit`` it reads the stop's own visit (``visitStatus``).
 */
export function tripVisitStatus(
	location: Pick<Location, 'trip_visit'> | null | undefined,
	visit: Pick<Visit, 'you_went'> | null | undefined
): 'visited' | 'visited_by_others' {
	const state = tripVisitState(location);
	if (state) return state.you ? 'visited' : 'visited_by_others';
	return visitStatus(visit) ?? 'visited_by_others';
}

/**
 * The date a "Visited" badge shows: the visit's own local date (``visitLocalDates``), else the
 * latest of the trip's visit dates. Shown for an Ideas or undated row, and for a stop whose visit
 * is on another day than the stop; null when it is on the stop's day.
 */
export function visitBadgeDate(
	stopDate: string | null | undefined,
	visit: Pick<Visit, 'start_date' | 'end_date' | 'timezone'> | null | undefined,
	state: Pick<TripVisitState, 'dates'> | null | undefined
): string | null {
	const day = visit ? visitLocalDates(visit).start : (state?.dates.at(-1) ?? null);
	if (!day) return null;
	return !stopDate || day !== stopDate ? day : null;
}

/**
 * The trip's locations after visits were marked or joined: each visit joins its location's
 * ``visits`` (replacing the one with its id), the location is visited when you went, and its
 * ``trip_visit`` is the one the server answered with (``tripVisits``, by location id), else kept.
 */
export function withMarkedVisits(
	locations: Location[],
	visits: Visit[],
	tripVisits: Record<string, TripVisit | null | undefined> = {}
): Location[] {
	return locations.map((location) => {
		const added = visits.filter((visit) => String(visit.location) === String(location.id));
		const state = tripVisits[String(location.id)];
		if (!added.length && !state) return location;
		const byId = new Map((location.visits ?? []).map((visit) => [visit.id, visit]));
		for (const visit of added) byId.set(visit.id, visit);
		return {
			...location,
			visits: [...byId.values()],
			// Visited means you went: someone else's visit does not count.
			is_visited: location.is_visited || added.some((visit) => visit.you_went),
			...(state ? { trip_visit: state } : {})
		};
	});
}

const EMPTY_TRIP_VISIT: TripVisit = { you: false, others: [], dates: [], visit_ids: [] };

function visitsKey(visits: Visit[] | null | undefined): string {
	return JSON.stringify(
		(visits ?? [])
			.map((visit) => [
				String(visit.id),
				visit.start_date,
				visit.end_date,
				visit.timezone,
				String(visit.collection ?? ''),
				(visit.travelers ?? []).map((person) => person.uuid).sort()
			])
			.sort((a, b) => String(a[0]).localeCompare(String(b[0])))
	);
}

/**
 * A trip location saved or linked through the location API, which sends no ``trip_visit``: the
 * row to show, and whether the trip must be read again (``stale``) so the state stays the
 * server's. The previous ``trip_visit`` is kept while the visits are unchanged; a new location
 * with no visits has none to count. Off a trip (``onTrip`` false) the row is used as it is.
 */
export function keepTripVisit(
	previous: Location | null | undefined,
	next: Location,
	onTrip: boolean
): { location: Location; stale: boolean } {
	if (!onTrip || next.trip_visit) return { location: next, stale: false };
	if (!previous) {
		return (next.visits ?? []).length
			? { location: next, stale: true }
			: { location: { ...next, trip_visit: EMPTY_TRIP_VISIT }, stale: false };
	}
	if (!previous.trip_visit) return { location: next, stale: true };
	// Until the trip is read again, the last state shows rather than another rule's.
	const location = { ...next, trip_visit: previous.trip_visit };
	return { location, stale: visitsKey(previous.visits) !== visitsKey(next.visits) };
}

/**
 * One entry per placement that can be a pin. A span is a single entry. A stop is coloured as its
 * row reads (``rowVisit``): by its own visit, else the trip's visit to the location, and not at all
 * while that visit has not started ("Planned", ``visitIsPlanned``).
 */
export function planPins(collection: Collection, now: Date = new Date()): PlanPin[] {
	const pins: PlanPin[] = [];
	for (const item of collection.itinerary ?? []) {
		const type = placementType(item);
		if (!type || !PIN_TYPES.has(type)) continue;
		const ideas = !item.day && !item.is_global;
		const shown = type === 'location' ? rowVisit(collection, item, String(item.object_id)) : null;
		const visitId = type === 'location' ? (shown?.id ?? null) : (item.logged_visit ?? null);
		// Only a stop's visit carries its travelers; a logged lodging or transport stays "visited".
		const status = !visitId
			? null
			: type === 'location'
				? visitIsPlanned(shown?.visit, now)
					? null
					: tripVisitStatus(
							findObject(collection, 'location', String(item.object_id)) as Location | null,
							shown?.visit ?? null
						)
				: 'visited';
		pins.push({
			type,
			objectId: String(item.object_id),
			dayIndex: item.day_index ?? null,
			spanEnd: item.span_end_index ?? item.day_index ?? null,
			optional: Boolean(item.is_optional),
			ideas,
			visited: status === 'visited',
			visitedByOthers: status === 'visited_by_others',
			visitId
		});
	}
	return pins;
}

function lngLat(latitude: unknown, longitude: unknown): [number, number] | null {
	// A missing coordinate is not 0: that is a point in the Atlantic.
	if (latitude == null || longitude == null) return null;
	const lat = typeof latitude === 'number' ? latitude : Number(latitude);
	const lon = typeof longitude === 'number' ? longitude : Number(longitude);
	if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
	return [lon, lat];
}

function samePoint(a: [number, number], b: [number, number]): boolean {
	return Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(a[1] - b[1]) < 1e-6;
}

/**
 * One day's stops that belong on a map, in plan order. Stays that started on an earlier day come
 * first, then this day's items.
 */
function dayStops(collection: Collection, day: number): CollectionItineraryItem[] {
	const items = (collection.itinerary ?? []).filter((item) => {
		const type = placementType(item);
		if (!type || !PIN_TYPES.has(type) || item.day_index == null) return false;
		const end = item.span_end_index ?? item.day_index;
		return item.day_index <= day && day <= end;
	});
	items.sort((a, b) => {
		const aStart = a.day_index ?? day;
		const bStart = b.day_index ?? day;
		const aContinued = aStart < day ? 0 : 1;
		const bContinued = bStart < day ? 0 : 1;
		if (aContinued !== bContinued) return aContinued - bContinued;
		if (aContinued === 0 && aStart !== bStart) return aStart - bStart;
		return a.order - b.order;
	});
	return items;
}

/**
 * The number each of a day's locations has on the map, by location id: 1 for the first one visited.
 * Lodging and transportation keep their icons and take no number, nor does a location the map
 * cannot show. A location planned twice that day keeps its first number.
 */
export function dayStopNumbers(collection: Collection, day: number): Map<string, number> {
	const numbers = new Map<string, number>();
	for (const item of dayStops(collection, day)) {
		const id = String(item.object_id);
		if (placementType(item) !== 'location' || numbers.has(id)) continue;
		const location = findObject(collection, 'location', id) as Location | null;
		if (!location || !lngLat(location.latitude, location.longitude)) continue;
		numbers.set(id, numbers.size + 1);
	}
	return numbers;
}

/** Map points for one day's stops, in order. A transport adds its origin, then its destination. */
export function dayStopPath(collection: Collection, day: number): [number, number][] {
	const points: [number, number][] = [];
	for (const item of dayStops(collection, day)) {
		const type = placementType(item);
		if (!type) continue;
		const obj = findObject(collection, type, String(item.object_id));
		if (!obj) continue;
		const next: [number, number][] = [];
		if (type === 'transportation') {
			const transport = obj as Transportation;
			const origin = lngLat(transport.origin_latitude, transport.origin_longitude);
			const destination = lngLat(transport.destination_latitude, transport.destination_longitude);
			if (origin) next.push(origin);
			if (destination && (!origin || !samePoint(origin, destination))) next.push(destination);
		} else {
			const place = obj as Location | Lodging;
			const point = lngLat(place.latitude, place.longitude);
			if (point) next.push(point);
		}
		for (const point of next) {
			const last = points[points.length - 1];
			if (!last || !samePoint(last, point)) points.push(point);
		}
	}
	return points;
}

/** The dates a placement covers, from its projected start through a span. */
export function placementRange(
	item: CollectionItineraryItem
): { start: string; end: string } | null {
	const start = dateOnly(item.date);
	if (!start || item.day_index == null) return null;
	const extra =
		item.span_end_index != null && item.span_end_index > item.day_index
			? item.span_end_index - item.day_index
			: 0;
	return { start, end: addDays(start, extra) };
}

/**
 * Whether the stop's location has a visit on the stop's days, linked or not. For showing a day once
 * (the calendar); whether a stop was visited is ``recordedVisitId``.
 */
export function hasVisitOnPlacementDays(
	collection: Collection,
	item: CollectionItineraryItem
): boolean {
	if (item.logged_visit) return true;
	const range = placementRange(item);
	if (!range) return false;
	const location = (collection.locations ?? []).find(
		(entry) => String(entry.id) === String(item.object_id)
	);
	return (location?.visits ?? []).some((visit) => {
		const { start, end } = visitLocalDates(visit);
		return Boolean(start && end && start <= range.end && end >= range.start);
	});
}

/** The visit this stop was marked visited with, or null. */
export function recordedVisitId(
	_collection: Collection,
	item: CollectionItineraryItem | null | undefined
): string | null {
	return item?.logged_visit ?? null;
}

/**
 * Whether ``visit``, one of a trip location's, belongs to the trip: it was marked visited from it, or
 * (older data, with no trip) it started within the trip's dates, on its local date
 * (``visitLocalDates``). The server's ``trip_visits_q`` for one visit; whether a location was
 * visited on the trip is ``tripVisitState``.
 */
export function isTripVisit(
	collection: Pick<Collection, 'id' | 'start_date' | 'end_date'>,
	visit: Pick<Visit, 'collection' | 'start_date'> & Partial<Pick<Visit, 'end_date' | 'timezone'>>
): boolean {
	if (visit.collection) return String(visit.collection) === String(collection.id);
	const start = visitLocalDates(visit).start;
	const from = dateOnly(collection.start_date);
	const to = dateOnly(collection.end_date);
	return Boolean(start && from && to && from <= start && start <= to);
}

/** The visits of this trip among a trip location's ``visits``, the ones its ``trip_visit`` counts. */
export function tripVisitsAt(
	collection: Pick<Collection, 'id' | 'start_date' | 'end_date'>,
	location: Pick<Location, 'visits' | 'trip_visit'> | null | undefined
): Visit[] {
	// The server's state names the trip's visits here. Another trip's visit reads with no trip to
	// someone not on it, so the client's own rule (``isTripVisit``) is only for a payload without one.
	const state = tripVisitState(location);
	const counted = state ? new Set(state.visitIds) : null;
	return (location?.visits ?? []).filter((visit) =>
		counted ? counted.has(String(visit.id)) : isTripVisit(collection, visit)
	);
}

/**
 * The latest visit of this trip to a location that is not on the plan (marked from "Not on plan",
 * or kept when its stop was removed), so its row shows it was visited instead of Mark visited.
 */
export function tripVisitOf(collection: Collection, locationId: string): Visit | null {
	const location = (collection.locations ?? []).find(
		(entry) => String(entry.id) === String(locationId)
	);
	const visits = tripVisitsAt(collection, location);
	visits.sort((a, b) => String(b.start_date ?? '').localeCompare(String(a.start_date ?? '')));
	return visits[0] ?? null;
}

/**
 * The visit a location row shows. A stop on a dated day shows its own visit, else a visit of the
 * trip whose local dates cover its day(s) (the server's overlap rule), so a second stop on a later
 * day is marked on its own. An Ideas stop or a location off the plan shows the trip's visit
 * (``tripVisitOf``). ``visit`` is null when the collection does not carry the stop's visit.
 */
export function rowVisit(
	collection: Collection,
	item: CollectionItineraryItem | null | undefined,
	locationId: string
): { id: string; visit: Visit | null } | null {
	const own = recordedVisitId(collection, item);
	if (own) return { id: own, visit: recordedVisit(collection, item) };
	const range = item ? placementRange(item) : null;
	if (!range) {
		const trip = tripVisitOf(collection, locationId);
		return trip ? { id: String(trip.id), visit: trip } : null;
	}
	const location = (collection.locations ?? []).find(
		(entry) => String(entry.id) === String(locationId)
	);
	const covering = tripVisitsAt(collection, location)
		.map((visit) => ({ visit, dates: visitLocalDates(visit) }))
		.filter(
			({ dates }) =>
				dates.start && dates.end && dates.start <= range.end && dates.end >= range.start
		)
		.sort((a, b) => String(a.dates.start).localeCompare(String(b.dates.start)));
	const match = covering[0]?.visit;
	return match ? { id: String(match.id), visit: match } : null;
}

/**
 * A visit that has not started (older data, saved before visits had to be in the past): its row
 * reads "Planned", not visited (``visitHasStarted``, the server's ``has_started``).
 */
export function visitIsPlanned(
	visit: Parameters<typeof visitHasStarted>[0] | null | undefined,
	now: Date = new Date()
): boolean {
	return Boolean(visit?.start_date) && !visitHasStarted(visit!, now);
}

/**
 * What a location row offers for marking it visited: ``mark`` (Mark visited) for someone who can
 * edit the trip, ``ask_editor`` (a hint) for a viewer on the trip where an editor would see Mark
 * visited, else nothing. Not on a span's later day, a row already visited or a day still to come;
 * off the plan it is a new visit, which needs an account (not a guest link).
 */
export function markVisitedAction(row: {
	canModify: boolean;
	/** The signed-in person is on the trip (its owner or a member, viewers included). */
	member: boolean;
	continuation: boolean;
	isLocation: boolean;
	logged: boolean;
	placed: boolean;
	signedIn: boolean;
	stopDate: string | null;
	today: string;
}): 'mark' | 'ask_editor' | null {
	const markable =
		!row.continuation &&
		row.isLocation &&
		!row.logged &&
		(row.placed || row.signedIn) &&
		!(row.stopDate && row.stopDate > row.today);
	if (!markable) return null;
	if (row.canModify) return 'mark';
	return row.member && row.signedIn ? 'ask_editor' : null;
}

/**
 * What Mark visited in the wrap-up review marks (R6): for each location, its first stop on a day
 * (by day, then order) with no visit yet, marked for that day as the planner's Mark visited does.
 * A location with no such stop is ``skipped``: one in Ideas or off the plan has no day in the
 * review, and a stop on a day after ``today`` cannot be marked yet.
 */
export function reviewMarks(
	collection: Pick<Collection, 'itinerary'>,
	locationIds: string[],
	today: string
): { marks: { locationId: string; itemId: string }[]; skipped: string[] } {
	const marks: { locationId: string; itemId: string }[] = [];
	const skipped: string[] = [];
	for (const locationId of locationIds) {
		const stop = (collection.itinerary ?? [])
			.filter(
				(item) =>
					placementType(item) === 'location' &&
					String(item.object_id) === String(locationId) &&
					item.day &&
					item.day_index &&
					!item.logged_visit &&
					!(dateOnly(item.date) && dateOnly(item.date)! > today)
			)
			.sort(
				(a, b) => (a.day_index ?? 0) - (b.day_index ?? 0) || (a.order ?? 0) - (b.order ?? 0)
			)[0];
		if (stop) marks.push({ locationId: String(locationId), itemId: String(stop.id) });
		else skipped.push(String(locationId));
	}
	return { marks, skipped };
}

/**
 * Who the wrap-up review's Mark visited puts on its visits, as Mark visited on one stop decides:
 * on a trip with no one else, nobody is asked (just you); with company, the people picked last time
 * on this trip (``remembered``) in one tap; with none remembered, ``ask`` once.
 */
export function reviewTravelers(
	collaboratorUuids: string[],
	currentUserUuid: string | null,
	remembered: string[]
): { ask: true } | { ask: false; picks: string[] | undefined } {
	if (!collaboratorUuids.some((uuid) => uuid !== currentUserUuid)) {
		return { ask: false, picks: undefined };
	}
	return remembered.length ? { ask: false, picks: [...remembered] } : { ask: true };
}

/** The visit behind a logged stop, when the collection carries it. */
export function recordedVisit(
	collection: Collection,
	item: CollectionItineraryItem | null | undefined
): Visit | null {
	const id = recordedVisitId(collection, item);
	if (!id || !item) return null;
	const location = (collection.locations ?? []).find(
		(entry) => String(entry.id) === String(item.object_id)
	);
	return (location?.visits ?? []).find((visit) => visit.id === id) ?? null;
}

// Per person as well as per trip, so two accounts on one browser never share their picks.
const travelersKey = (userUuid: string, collectionId: string) =>
	`trip-travelers:v3:${userUuid}:${collectionId}`;

/** The people this user picked last time on this device for Log visit on this trip, or none. */
export function rememberedTravelers(collectionId: string, userUuid: string | null): string[] {
	try {
		if (!userUuid || typeof localStorage === 'undefined') return [];
		const parsed = JSON.parse(localStorage.getItem(travelersKey(userUuid, collectionId)) ?? 'null');
		return Array.isArray(parsed) ? parsed.filter((uuid) => typeof uuid === 'string') : [];
	} catch {
		return [];
	}
}

/** On a trip of at most this many people (you and up to three others), everyone starts checked. */
export const PRETICK_EVERYONE_UP_TO = 4;

/** The remembered picks that are still on the trip, or none: Log visit then logs with them in one tap. */
export function rememberedOnTrip(
	collectionId: string,
	collaboratorUuids: string[],
	currentUserUuid: string | null
): string[] {
	const here = new Set(collaboratorUuids);
	if (currentUserUuid) here.add(currentUserUuid);
	return rememberedTravelers(collectionId, currentUserUuid).filter((uuid) => here.has(uuid));
}

/**
 * Who starts checked when nothing is remembered: everyone on a small trip (you and up to three
 * others), else just you.
 */
export function defaultTravelers(
	collaboratorUuids: string[],
	currentUserUuid: string | null
): string[] {
	const people = [
		...new Set([...(currentUserUuid ? [currentUserUuid] : []), ...collaboratorUuids])
	];
	if (people.length <= PRETICK_EVERYONE_UP_TO) return people;
	return currentUserUuid ? [currentUserUuid] : [];
}

/**
 * Who Log visit starts with: ``keep`` (what was just checked, when the prompt reopens because the
 * server asked for a date), else the last picks that are still on the trip, else everyone on a
 * small trip or just the current user on a big one. The picks may leave the current user off.
 */
export function initialTravelers(
	collectionId: string,
	collaboratorUuids: string[],
	currentUserUuid: string | null,
	keep?: string[]
): string[] {
	if (keep) return [...keep];
	const remembered = rememberedOnTrip(collectionId, collaboratorUuids, currentUserUuid);
	if (remembered.length) return remembered;
	return defaultTravelers(collaboratorUuids, currentUserUuid);
}

/**
 * Who to name on a logged visit: the people picked, or, when nobody was asked (a trip with no one
 * else on it), just you. Only a guest link, which has no account, names nobody and leaves it to
 * the server.
 */
export function travelersToSend(
	picked: string[] | undefined,
	currentUserUuid: string | null
): string[] | undefined {
	if (picked) return picked;
	return currentUserUuid ? [currentUserUuid] : undefined;
}

/** Keep the picks so this user's next Log visit on this trip starts from them. */
export function rememberTravelers(
	collectionId: string,
	userUuid: string | null,
	uuids: string[]
): void {
	try {
		if (!userUuid || typeof localStorage === 'undefined') return;
		localStorage.setItem(travelersKey(userUuid, collectionId), JSON.stringify(uuids));
	} catch {
		// Storage can be blocked; the picks just are not remembered.
	}
}

/** HH:MM from an API time (HH:MM:SS) or an empty string. */
export function clockValue(value: string | null | undefined): string {
	return value ? value.slice(0, 5) : '';
}

export function dateOnly(value: string | null | undefined): string | null {
	if (!value) return null;
	return value.split('T')[0];
}

/** Whole days between two date-only strings, `to - from`. */
export function daysBetween(from: string | null, to: string | null): number {
	if (!from || !to) return 0;
	const a = Date.parse(`${from}T00:00:00Z`);
	const b = Date.parse(`${to}T00:00:00Z`);
	if (Number.isNaN(a) || Number.isNaN(b)) return 0;
	return Math.round((b - a) / 86_400_000);
}

/**
 * The calendar date of a lodging or transport time, as the server reads it: an all-day entry
 * (UTC midnight with no zone, `isAllDayEntry`) is its date; a timed one is read in its own zone,
 * or in UTC without one. A 7 PM check-in in New York (00:00 UTC) is on its New York date.
 */
export function bookingDate(
	value: string | null | undefined,
	timezone: string | null | undefined
): string | null {
	if (!value) return null;
	if (isAllDayEntry(value, timezone)) return dateOnly(value);
	const instant = DateTime.fromISO(value, { zone: 'utc' });
	if (!instant.isValid) return dateOnly(value);
	const local = timezone ? instant.setZone(timezone) : instant;
	return (local.isValid ? local : instant).toISODate();
}

/** When a booking time is, read in `zone` (`bookingDate`): its date, HH:MM clock (null all day), and zone. */
type BookedTime = {
	date: string;
	clock: string | null;
	zone: string | null;
	/** The zone's short name at that moment ("EST", "GMT+1"); null all day or without a zone. */
	abbrev: string | null;
};

function bookedAt(
	value: string | null | undefined,
	zone: string | null | undefined
): BookedTime | null {
	const date = bookingDate(value, zone);
	if (!value || !date) return null;
	const allDay = { date, clock: null, zone: zone || null, abbrev: null };
	if (isAllDayEntry(value, zone)) return allDay;
	const instant = DateTime.fromISO(value, { zone: 'utc' });
	if (!instant.isValid) return allDay;
	const local = zone ? instant.setZone(zone) : instant;
	const zoned = zone && local.isValid;
	return {
		...allDay,
		clock: (zoned ? local : instant).toFormat('HH:mm'),
		abbrev: zoned ? local.offsetNameShort : null
	};
}

/**
 * When a lodging or transport starts, in its own zone: the check-in or departure date, and its
 * HH:MM clock (null for an all-day entry). Null for other types or without a start. An Ideas row
 * shows it, since a booking moved to Ideas keeps its dates.
 */
export function bookedStart(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined
): BookedTime | null {
	if (!record) return null;
	if (type === 'lodging')
		return bookedAt((record as Lodging).check_in, (record as Lodging).timezone);
	if (type === 'transportation') {
		const transport = record as Transportation;
		return bookedAt(transport.date, transport.start_timezone);
	}
	return null;
}

/**
 * When a lodging or transport ends, in its own zone: the check-out or arrival date and HH:MM clock
 * (null clock for an all-day entry). A transport's arrival reads in its end zone, or its start
 * zone without one. Null for other types or without an end.
 */
export function bookedEnd(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined
): BookedTime | null {
	if (!record) return null;
	if (type === 'lodging')
		return bookedAt((record as Lodging).check_out, (record as Lodging).timezone);
	if (type === 'transportation') {
		const transport = record as Transportation;
		return bookedAt(transport.end_date, transport.end_timezone || transport.start_timezone);
	}
	return null;
}

/**
 * "Night n of N" for a lodging shown on plan day `dayIndex`, when the stay starts on `startIndex`.
 * N is the stay's nights (`bookingExtraDays` + 1). Null for other types, a one-night stay, or a
 * day outside the stay.
 */
export function nightOf(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined,
	startIndex: number | null | undefined,
	dayIndex: number | null | undefined
): { n: number; of: number } | null {
	if (type !== 'lodging' || !startIndex || !dayIndex) return null;
	const extra = bookingExtraDays(type, record);
	if (extra === null) return null;
	const of = extra + 1;
	const n = dayIndex - startIndex + 1;
	if (of < 2 || n < 1 || n > of) return null;
	return { n, of };
}

export function addDays(iso: string, days: number): string {
	const base = new Date(`${iso}T00:00:00Z`);
	base.setUTCDate(base.getUTCDate() + days);
	return base.toISOString().slice(0, 10);
}

/**
 * The days a lodging or transport covers after its start day, from its own dates: a stay's nights
 * less one, or a journey's departure-to-arrival days, each read in its own zone (`bookingDate`).
 * Null for other types or a booking missing a date. The server reads the same length
 * (`booking_extra_days`): a booking keeps it unless the user picks another end.
 */
export function bookingExtraDays(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined
): number | null {
	if (!record) return null;
	if (type === 'lodging') {
		const lodging = record as Lodging;
		const start = bookingDate(lodging.check_in, lodging.timezone);
		const end = bookingDate(lodging.check_out, lodging.timezone);
		if (!start || !end) return null;
		return Math.max(daysBetween(start, end) - 1, 0);
	}
	if (type === 'transportation') {
		const transport = record as Transportation;
		const start = bookingDate(transport.date, transport.start_timezone);
		const end = bookingDate(transport.end_date, transport.end_timezone || transport.start_timezone);
		if (!start || !end) return null;
		return Math.max(daysBetween(start, end), 0);
	}
	return null;
}

/**
 * The last day a lodging or transport covers when it starts on `startIndex`, from its own dates,
 * or null for one day. Not clipped to the trip: an end past the last day is sent as is, and the
 * server clips only the plan span while the booking keeps its full length.
 */
export function spanEndFromRecord(
	type: PlanObjectType,
	record: PlanObject,
	startIndex: number
): number | null {
	const extra = bookingExtraDays(type, record);
	return extra ? startIndex + extra : null;
}

/**
 * The last day to suggest for a location put on `startIndex`: that of its longest visit starting on
 * that day's date, clipped to the trip. Null for one day, or when no visit starts then. Only a
 * suggestion: the plan never follows the visit afterwards.
 */
export function spanEndFromVisit(
	location: Pick<Location, 'visits'>,
	startIndex: number,
	days: CollectionItineraryDay[]
): number | null {
	const date = dateOnly(days.find((day) => day.index === startIndex)?.date);
	if (!date) return null;
	const lengths = (location.visits ?? [])
		.map(visitLocalDates)
		.filter(({ start }) => start === date)
		.map(({ start, end }) => daysBetween(start, end));
	const end = Math.min(startIndex + Math.max(0, ...lengths), days.length);
	return end > startIndex ? end : null;
}

/**
 * The trip day a header-created record is placed on. A lodging or transport goes on the day that
 * matches its own check-in or departure date (in its own zone), or null (stays in Ideas) when no
 * trip day has that date. Anything else goes on `fallbackDay`, today's day.
 */
export function placementDayFor(
	collection: Collection,
	type: PlanObjectType,
	record: PlanObject,
	fallbackDay: number | null
): number | null {
	if (type !== 'lodging' && type !== 'transportation') return fallbackDay;
	const date = bookedStart(type, record)?.date;
	if (!date) return null;
	return indexedDays(collection).find((day) => dateOnly(day.date) === date)?.index ?? null;
}

/** A lodging or transport whose start date is none of the trip's day dates, so it stays in Ideas. */
export function startsOutsideTrip(
	collection: Collection,
	type: PlanObjectType,
	record: PlanObject
): boolean {
	return (
		indexedDays(collection).some((day) => day.date) &&
		Boolean(bookedStart(type, record)?.date) &&
		placementDayFor(collection, type, record, null) === null
	);
}

/**
 * A transport with both dates: the plan never changes its arrival, so its span is always its own
 * departure-to-arrival days and no end can be picked (the server's `has_fixed_length`, P2-h).
 */
export function hasFixedLength(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined
): boolean {
	return type === 'transportation' && bookingExtraDays(type, record) !== null;
}

/**
 * Whether a booking's plan span follows its own dates (`spanEndFromRecord`), as the server's
 * `_placement_span` does: a lodging or transport with both dates, in a trip whose days have dates,
 * or not yet on a day, and a fully dated transport always. In a trip with no start date a stay
 * already on a day keeps the span the user chose, since there are no day dates to follow.
 */
export function followsOwnDates(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined,
	{ tripDated, onADay }: { tripDated: boolean; onADay: boolean }
): boolean {
	return (
		bookingExtraDays(type, record) !== null &&
		(tripDated || !onADay || hasFixedLength(type, record))
	);
}

/**
 * The "Ends on" choices for a placement starting on `startIndex` in a `dayCount`-day trip: whether
 * "Same day" is offered, the later trip days, and the days past the trip (`endsAfterTrip` of
 * `ends`). A fully dated transport is `fixed`: its own end is the only choice, shown as text.
 */
export function spanEndOptions(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined,
	startIndex: number,
	dayCount: number,
	...ends: (number | null | undefined)[]
): { fixed: boolean; sameDay: boolean; inTrip: number[]; afterTrip: number[] } {
	if (type && record && hasFixedLength(type, record)) {
		const end = spanEndFromRecord(type, record, startIndex);
		return {
			fixed: true,
			sameDay: end === null,
			inTrip: end !== null && end <= dayCount ? [end] : [],
			afterTrip: end !== null && end > dayCount ? [end] : []
		};
	}
	const inTrip: number[] = [];
	for (let index = startIndex + 1; index <= dayCount; index++) inTrip.push(index);
	return { fixed: false, sameDay: true, inTrip, afterTrip: endsAfterTrip(dayCount, ...ends) };
}

/**
 * The move a placement edit makes, or null when it leaves the row where it is. A dated booking's
 * chosen end is compared with the end of its own dates (`spanEndFromRecord`, unclipped), not the
 * plan span the server clipped to the trip; otherwise shortening a stay that runs past the trip
 * to the last day would look unchanged. In a trip with no start date (`tripDated` false) a booking
 * on a day keeps its stored span (`followsOwnDates`), so the chosen end is compared with that.
 * `span_end_index` is sent only when one was chosen.
 */
export function placementMove(
	row: Pick<PlanRow, 'type' | 'object'>,
	item: Pick<CollectionItineraryItem, 'day_index' | 'is_global' | 'span_end_index'>,
	payload: Pick<PlacementPayload, 'day_index' | 'is_global' | 'span_end_index' | 'position'>,
	tripDated = true
): {
	day_index: number | null;
	is_global: boolean;
	span_end_index?: number | null;
	order?: number;
} | null {
	const currentWhere = item.is_global ? 'global' : (item.day_index ?? null);
	const nextWhere = payload.is_global ? 'global' : payload.day_index;
	const spanChosen = payload.span_end_index !== undefined;
	const dated = followsOwnDates(row.type, row.object, {
		tripDated,
		onADay: Boolean(item.day_index)
	});
	const currentEnd =
		dated && row.type && row.object && item.day_index
			? spanEndFromRecord(row.type, row.object, item.day_index)
			: (item.span_end_index ?? null);
	const spanChanged = spanChosen && (payload.span_end_index ?? null) !== currentEnd;
	// The server clamps the position to the day's list, so a big number is "last".
	const order =
		payload.position && payload.day_index !== null
			? payload.position === 'first'
				? 0
				: LAST_POSITION
			: undefined;
	if (currentWhere === nextWhere && !spanChanged && order === undefined) return null;
	return {
		day_index: payload.day_index,
		is_global: payload.is_global,
		...(spanChosen && { span_end_index: payload.span_end_index ?? null }),
		...(order !== undefined && { order })
	};
}

const LAST_POSITION = 10000;

/**
 * The day "Move to today" puts a missed stop on: today's day, while the trip is in progress, for a
 * stop whose last day is before today and was not visited. Null for anything else, including a
 * stop that spans today.
 */
export function missedStopTarget(
	collection: Pick<Collection, 'start_date' | 'end_date' | 'timezone'>,
	item:
		| Pick<CollectionItineraryItem, 'day_index' | 'span_end_index' | 'is_global' | 'date'>
		| null
		| undefined,
	visited: boolean,
	now: Date = new Date()
): number | null {
	if (!item?.day_index || item.is_global || visited) return null;
	const today = defaultPlanDay(collection, now);
	const date = dateOnly(item.date);
	if (today === null || !date) return null;
	const lastDay = addDays(date, (item.span_end_index ?? item.day_index) - item.day_index);
	return lastDay < tripToday(collection.timezone, now) ? today : null;
}

/** Ends past the trip's last day the "Ends on" list offers: up to the booking's own end and the chosen one. */
export function endsAfterTrip(dayCount: number, ...ends: (number | null | undefined)[]): number[] {
	const last = Math.max(0, ...ends.filter((end): end is number => typeof end === 'number'));
	const days: number[] = [];
	for (let index = dayCount + 1; index <= last; index++) days.push(index);
	return days;
}

export function browserTimezone(): string | undefined {
	try {
		return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
	} catch {
		return undefined;
	}
}

export type PlanError = {
	error?: string;
	code?: string;
	item_count?: number;
	day_indexes?: number[];
};

export type PlanResponse<T = any> = {
	ok: boolean;
	status: number;
	data: T & PlanError;
};

export async function planRequest<T = any>(
	url: string,
	method: 'GET' | 'POST' | 'PATCH' | 'DELETE',
	body?: unknown
): Promise<PlanResponse<T>> {
	let res: Response;
	try {
		res = await fetch(url, {
			method,
			headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
			body: body === undefined ? undefined : JSON.stringify(body)
		});
	} catch {
		// No connection: a failed request like any other, so the caller says so.
		return { ok: false, status: 0, data: null as any };
	}
	let data: any = null;
	if (res.status !== 204) {
		data = await res.json().catch(() => null);
	}
	return { ok: res.ok, status: res.status, data };
}

/** The message to show for a failed plan request. */
export const errorMessage = apiErrorMessage;

/** A fingerprint of the stored plan, used to notice changes made by someone else. */
export function planFingerprint(collection: Collection): string {
	const items = (collection.itinerary ?? [])
		.map((item) => `${item.id}:${item.updated_at ?? ''}`)
		.sort()
		.join('|');
	const days = indexedDays(collection)
		.map((day) => `${day.id}:${day.index}:${day.updated_at}`)
		.join('|');
	return `${collection.day_count ?? ''}#${collection.start_date ?? ''}#${days}#${items}`;
}
