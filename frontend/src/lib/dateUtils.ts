// @ts-ignore
import { DateTime } from 'luxon';
import type { Checklist, Collection, Lodging, Note, Transportation, Visit } from './types';
import { isAllDay, isVisitAllDay, allDayDatePart } from '#lib';
import {
	DEFAULT_DATE_FORMAT,
	formatDisplayDate,
	formatDateRange,
	formatDisplayDateTime,
	formatDisplayTime,
	prefersHour12,
	resolveDateFormatLocale,
	type DateFormatPreference
} from '#lib/dateFormat.js';

/**
 * Convert a UTC ISO date to a datetime-local value in the specified timezone
 */
export function toLocalDatetime(
	utcDate: string | null,
	timezone: string = Intl.DateTimeFormat().resolvedOptions().timeZone
): string {
	if (!utcDate) return '';
	const dt = DateTime.fromISO(utcDate, { zone: 'UTC' });
	if (!dt.isValid) return '';
	const isoString = dt.setZone(timezone).toISO({
		suppressSeconds: true,
		includeOffset: false
	});
	return isoString ? isoString.slice(0, 16) : '';
}

/**
 * Convert a local datetime to UTC
 */
export function toUTCDatetime(
	localDate: string,
	timezone: string = Intl.DateTimeFormat().resolvedOptions().timeZone,
	allDay: boolean = false
): string | null {
	if (!localDate) return null;
	if (allDay) {
		// Treat as date only, set UTC midnight
		return DateTime.fromISO(localDate, { zone: 'UTC' })
			.startOf('day')
			.toISO({ suppressMilliseconds: true });
	}
	return DateTime.fromISO(localDate, { zone: timezone })
		.toUTC()
		.toISO({ suppressMilliseconds: true });
}

/**
 * Updates local datetime values based on UTC date and timezone
 */
export function updateLocalDate({
	utcDate,
	timezone
}: {
	utcDate: string | null;
	timezone: string;
}) {
	return { localDate: toLocalDatetime(utcDate, timezone) };
}

/**
 * Updates UTC datetime values based on local datetime and timezone
 */
export function updateUTCDate({
	localDate,
	timezone,
	allDay = false
}: {
	localDate: string;
	timezone: string;
	allDay?: boolean;
}) {
	return { utcDate: toUTCDatetime(localDate, timezone, allDay) };
}

/** Strip the time portion from a local date/datetime string for all-day inputs. */
export function toDateOnlyLocal(localDate: string): string {
	if (!localDate) return '';
	return localDate.split('T')[0];
}

/**
 * Add default start/end times when switching from all-day to timed inputs: midnight and 23:59,
 * or the given `clock` (HH:MM), as a lodging's hotel hours.
 */
export function toTimedLocalDefault(localDate: string, end = false, clock?: string): string {
	if (!localDate) return '';
	const datePart = toDateOnlyLocal(localDate);
	return `${datePart}T${clock ?? (end ? '23:59' : '00:00')}`;
}

/** Hotel hours (Q30): a new lodging checks in at 3 PM and out at 11 AM, in its own zone. */
export const LODGING_CHECK_IN_CLOCK = '15:00';
export const LODGING_CHECK_OUT_CLOCK = '11:00';

/**
 * The check-out a new stay gets from its check-in (a datetime-local value or a date): the next
 * morning at 11 AM, or the next day for an all-day stay. Empty without a check-in.
 */
export function defaultLodgingCheckOut(localStart: string, allDay: boolean): string {
	if (!localStart) return '';
	const next = DateTime.fromISO(toDateOnlyLocal(localStart), { zone: 'UTC' }).plus({ days: 1 });
	if (!next.isValid) return '';
	const day = next.toISODate() ?? '';
	return allDay ? day : `${day}T${LODGING_CHECK_OUT_CLOCK}`;
}

/**
 * The arrival a new journey gets from its departure (T11): its start date when all-day; when
 * timed, the departure moment read in the arrival zone, so it is never before the departure.
 * Empty without a departure.
 */
export function defaultTransportEnd(
	localStart: string,
	allDay: boolean,
	departureZone: string,
	arrivalZone: string
): string {
	if (!localStart) return '';
	if (allDay) return toDateOnlyLocal(localStart);
	const start = DateTime.fromISO(localStart, { zone: departureZone || 'UTC' });
	if (!start.isValid) return '';
	return start.setZone(arrivalZone || departureZone || 'UTC').toFormat("yyyy-MM-dd'T'HH:mm");
}

/**
 * The date (YYYY-MM-DD) a date picker opens on (#757): its own value's, else `defaultView`'s (an
 * end picker passes the start), else none, which opens on today.
 */
export function pickerViewDate(
	value: string | null | undefined,
	defaultView: string | null | undefined
): string {
	return toDateOnlyLocal(value || '') || toDateOnlyLocal(defaultView || '');
}

/**
 * Whether an end may follow a start, comparing the two moments (so an arrival at an earlier
 * local clock in another zone is fine). `error` is an i18n key for the form to show.
 */
export function validateDateRange(
	startDate: string,
	endDate: string
): { valid: boolean; error?: string } {
	if (endDate && !startDate) {
		return { valid: false, error: 'adventures.start_required_for_end' };
	}
	if (
		startDate &&
		endDate &&
		DateTime.fromISO(startDate, { zone: 'utc' }).toMillis() >
			DateTime.fromISO(endDate, { zone: 'utc' }).toMillis()
	) {
		return { valid: false, error: 'adventures.end_before_start' };
	}
	return { valid: true };
}

/**
 * The date-range error for a form's local entries, or '' when they may be saved: each end is read
 * in its own zone (a journey lands in another), then ``validateDateRange``. Forms derive their
 * error and their save button from this, so any edit (a date or a zone) re-decides it.
 */
export function validateLocalRange({
	start,
	end,
	startZone,
	endZone,
	allDay
}: {
	start: string;
	end: string;
	startZone: string;
	endZone: string;
	allDay: boolean;
}): string {
	const result = validateDateRange(
		toUTCDatetime(start, startZone, allDay) ?? '',
		toUTCDatetime(end, endZone, allDay) ?? ''
	);
	return result.valid ? '' : result.error || 'adventures.invalid_date_range';
}

export function formatDateInTimezone(
	utcDate: string,
	timezone: string | null,
	preference: DateFormatPreference = DEFAULT_DATE_FORMAT
): string {
	return formatDisplayDateTime(utcDate, preference, timezone);
}

/** When a visit was, saying each date once: "Jun 14, 2025", "Jun 14 – 16, 2025", "Jun 14, 2025, 3:00 PM – 5:00 PM". */
export function formatVisitWhen(
	visit: Pick<Visit, 'start_date' | 'end_date' | 'timezone'>,
	preference: DateFormatPreference = DEFAULT_DATE_FORMAT
): string {
	const { start_date: start, end_date: end } = visit;
	if (isVisitAllDay(start, end)) {
		return formatDateRange(start.slice(0, 10), (end || start).slice(0, 10), preference);
	}
	const local = (utc: string) => toLocalDatetime(utc, visit.timezone || undefined);
	const [fromDay, fromTime] = local(start).split('T');
	const [toDay, toTime] = local(end || start).split('T');
	const from = `${formatDisplayDate(fromDay, preference)}, ${formatDisplayTime(fromTime, preference)}`;
	if (fromDay !== toDay) {
		return `${from} – ${formatDisplayDate(toDay, preference)}, ${formatDisplayTime(toTime, preference)}`;
	}
	return fromTime === toTime ? from : `${from} – ${formatDisplayTime(toTime, preference)}`;
}

/** The viewer's own IANA time zone. */
export function localTimeZone(): string {
	return Intl.DateTimeFormat().resolvedOptions().timeZone ?? 'UTC';
}

/**
 * The zone a new visit, stay or journey starts in (#653, #801): the trip's time zone when it is
 * entered inside a trip that has one, otherwise this browser's. A trip's 'UTC' is a zone someone
 * chose (Q24: the placeholder older trips held is cleared on the server). A folder has no zone of
 * its own, whatever it stores.
 */
export function defaultTimezone(
	collection?: { timezone?: string | null; type?: string | null } | null
): string {
	const tripZone = collection?.type === 'folder' ? null : collection?.timezone;
	return tripZone || localTimeZone();
}

/**
 * Describe the zone a time was entered in. `differs` is true only when it isn't the viewer's
 * zone, so callers can show a zone chip just when it matters.
 */
export function timezoneInfo(
	zone: string | null | undefined,
	labels: { tripZone: string; yourTime: string }
): { label: string; differs: boolean; tip: string | null } {
	const local = localTimeZone();
	const label = zone ?? local;
	const differs = !!zone && zone !== local;
	return {
		label,
		differs,
		tip: differs ? `${labels.tripZone}: ${label}. ${labels.yourTime}: ${local}.` : null
	};
}

/** A timed value split into a date and a clock time, both in `timezone`. */
export function formatDateTimeParts(
	utcDate: string,
	timezone: string | null,
	preference: DateFormatPreference = DEFAULT_DATE_FORMAT
): { date: string; time: string } {
	const full = formatDisplayDateTime(utcDate, preference, timezone);
	try {
		const locale = resolveDateFormatLocale(preference);
		const when = new Date(utcDate);
		const date = new Intl.DateTimeFormat(locale, {
			timeZone: timezone || undefined,
			year: 'numeric',
			month: preference === 'ymd' ? '2-digit' : 'short',
			day: preference === 'ymd' ? '2-digit' : 'numeric'
		}).format(when);
		const time = new Intl.DateTimeFormat(locale, {
			timeZone: timezone || undefined,
			hour: '2-digit',
			minute: '2-digit',
			hour12: prefersHour12(preference)
		}).format(when);
		return { date, time };
	} catch {
		return { date: full, time: '' };
	}
}

/** Whole calendar days from `start` to `end`, inclusive of both (a one-day trip is 1). */
export function inclusiveDayCount(
	start: string | null | undefined,
	end: string | null | undefined
): number | null {
	if (!start || !end) return null;
	const a = DateTime.fromISO(start.split('T')[0]);
	const b = DateTime.fromISO(end.split('T')[0]);
	if (!a.isValid || !b.isValid) return null;
	return Math.max(1, Math.round(b.diff(a, 'days').days) + 1);
}

/**
 * Nights between a check-in and a check-out. Timed values are compared as calendar days in the
 * zone they were entered in, so a 23:00 check-in doesn't shift to the next day.
 */
export function nightsBetween(
	checkIn: string | null | undefined,
	checkOut: string | null | undefined,
	timezone?: string | null
): number | null {
	if (!checkIn || !checkOut) return null;
	const day = (value: string) =>
		isAllDay(value)
			? DateTime.fromISO(value.split('T')[0])
			: DateTime.fromISO(value, { zone: timezone || 'utc' }).startOf('day');
	const a = day(checkIn);
	const b = day(checkOut);
	if (!a.isValid || !b.isValid) return null;
	const nights = Math.round(b.diff(a, 'days').days);
	return nights > 0 ? nights : null;
}

export function formatUTCDate(utcDate: string | null): string {
	if (!utcDate) return '';
	const dateTime = DateTime.fromISO(utcDate);
	if (!dateTime.isValid) return '';
	return dateTime.toISO()?.slice(0, 16).replace('T', ' ') || '';
}

export function formatAllDayDate(
	dateString: string,
	preference: DateFormatPreference = DEFAULT_DATE_FORMAT
): string {
	return formatDisplayDate(dateString, preference);
}

// ==== FIXED TIMEZONE-AWARE DATE RANGE LOGIC ====

/**
 * Extracts start and end dates from various entity types (Luxon DateTime)
 * Returns also isAllDay flag for correct comparison logic
 */
function getEntityDateRange(entity: Visit | Transportation | Lodging | Note | Checklist): {
	start: DateTime | null;
	end: DateTime | null;
	isAllDay: boolean;
} {
	let start: DateTime | null = null;
	let end: DateTime | null = null;
	let isAllDayEvent = false;
	try {
		let timezone = (entity as Visit).timezone || Intl.DateTimeFormat().resolvedOptions().timeZone;
		if ('start_date' in entity && 'end_date' in entity) {
			isAllDayEvent = isVisitAllDay(entity.start_date, entity.end_date);
			if (isAllDayEvent) {
				start = entity.start_date
					? DateTime.fromISO(allDayDatePart(entity.start_date), { zone: 'UTC' }).startOf('day')
					: null;
				end = entity.end_date
					? DateTime.fromISO(allDayDatePart(entity.end_date), { zone: 'UTC' }).startOf('day')
					: null;
			} else {
				start = DateTime.fromISO(entity.start_date ?? '', { zone: 'UTC' }).setZone(timezone);
				end = DateTime.fromISO(entity.end_date ?? '', { zone: 'UTC' }).setZone(timezone);
			}
		} else if ('date' in entity && 'end_date' in entity) {
			isAllDayEvent = !!(entity.date && entity.date.length === 10);
			if (isAllDayEvent) {
				start = DateTime.fromISO(entity.date ?? '', { zone: 'UTC' }).startOf('day');
				end = DateTime.fromISO(entity.end_date ?? '', { zone: 'UTC' }).endOf('day');
			} else {
				start = DateTime.fromISO(entity.date ?? '', { zone: 'UTC' }).setZone(timezone);
				end = DateTime.fromISO(entity.end_date ?? '', { zone: 'UTC' }).setZone(timezone);
			}
		} else if ('check_in' in entity && 'check_out' in entity) {
			isAllDayEvent = !!(entity.check_in && entity.check_in.length === 10);
			if (isAllDayEvent) {
				start = DateTime.fromISO(entity.check_in ?? '', { zone: 'UTC' }).startOf('day');
				end = DateTime.fromISO(entity.check_out ?? '', { zone: 'UTC' }).endOf('day');
			} else {
				start = DateTime.fromISO(entity.check_in ?? '', { zone: 'UTC' }).setZone(timezone);
				end = DateTime.fromISO(entity.check_out ?? '', { zone: 'UTC' }).setZone(timezone);
			}
		} else if ('date' in entity) {
			isAllDayEvent = !!(entity.date && entity.date.length === 10);
			if (isAllDayEvent) {
				start = DateTime.fromISO(entity.date ?? '', { zone: 'UTC' }).startOf('day');
				end = start;
			} else {
				start = DateTime.fromISO(entity.date ?? '', { zone: 'UTC' }).setZone(timezone);
				end = start;
			}
		}
	} catch (error) {
		console.error('Error processing entity dates:', error);
	}
	return { start, end, isAllDay: isAllDayEvent };
}

/**
 * Extract collection start/end as Luxon DateTime w/allDay logic
 */
function getCollectionDateRange(collection: Collection): {
	start: DateTime | null;
	end: DateTime | null;
	isAllDay: boolean;
} {
	if (!collection.start_date || !collection.end_date) {
		return { start: null, end: null, isAllDay: false };
	}

	// Assume collection always uses full datetimes in ISO string
	const isAllDay = collection.start_date.length === 10 && collection.end_date.length === 10;
	const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const start = isAllDay
		? DateTime.fromISO(collection.start_date, { zone: 'UTC' }).startOf('day')
		: DateTime.fromISO(collection.start_date, { zone: 'UTC' }).setZone(timezone);
	const end = isAllDay
		? DateTime.fromISO(collection.end_date, { zone: 'UTC' }).endOf('day')
		: DateTime.fromISO(collection.end_date, { zone: 'UTC' }).setZone(timezone);
	return { start, end, isAllDay };
}

/**
 * Checks if an entity falls within a collection's date range (timezone-safe, all-day-aware)
 */
export function isEntityInCollectionDateRange(
	entity: Visit | Transportation | Lodging | Note | Checklist,
	collection: Collection
): boolean {
	if (!collection?.start_date || !collection.end_date) {
		return false;
	}

	const { start: entityStart, end: entityEnd, isAllDay: entityAllDay } = getEntityDateRange(entity);
	const {
		start: collStart,
		end: collEnd,
		isAllDay: collAllDay
	} = getCollectionDateRange(collection);

	// If any dates are missing, don't match
	if (!entityStart || !collStart || !collEnd) return false;

	// If either side is all-day, use date comparison
	if (entityAllDay || collAllDay) {
		// Compare only date components
		const entStartDate = entityStart.startOf('day');
		const entEndDate = (entityEnd || entityStart).endOf('day');
		const colStartDate = collStart.startOf('day');
		const colEndDate = collEnd.endOf('day');
		return entStartDate <= colEndDate && entEndDate >= colStartDate;
	} else {
		// Compare actual DateTimes
		const entEnd = entityEnd || entityStart;
		return entityStart <= collEnd && entEnd >= collStart;
	}
}

export function isEntityOutsideCollectionDateRange(
	entity: Visit | Transportation | Lodging | Note | Checklist,
	collection: Collection
): boolean {
	return !isEntityInCollectionDateRange(entity, collection);
}

export function getEntitiesInDateRange<
	T extends Visit | Transportation | Lodging | Note | Checklist
>(entities: T[], collection: Collection): T[] {
	return entities.filter((entity) => isEntityInCollectionDateRange(entity, collection));
}

export function getEntitiesOutsideDateRange<
	T extends Visit | Transportation | Lodging | Note | Checklist
>(entities: T[], collection: Collection): T[] {
	return entities.filter((entity) => isEntityOutsideCollectionDateRange(entity, collection));
}

/** The zones the server accepts: a mirror of the backend's `TIMEZONES` (core/timezones.py). */
export const VALID_TIMEZONES = [
	'UTC',
	'Africa/Abidjan',
	'Africa/Accra',
	'Africa/Addis_Ababa',
	'Africa/Algiers',
	'Africa/Asmara',
	'Africa/Asmera',
	'Africa/Bamako',
	'Africa/Bangui',
	'Africa/Banjul',
	'Africa/Bissau',
	'Africa/Blantyre',
	'Africa/Brazzaville',
	'Africa/Bujumbura',
	'Africa/Cairo',
	'Africa/Casablanca',
	'Africa/Ceuta',
	'Africa/Conakry',
	'Africa/Dakar',
	'Africa/Dar_es_Salaam',
	'Africa/Djibouti',
	'Africa/Douala',
	'Africa/El_Aaiun',
	'Africa/Freetown',
	'Africa/Gaborone',
	'Africa/Harare',
	'Africa/Johannesburg',
	'Africa/Juba',
	'Africa/Kampala',
	'Africa/Khartoum',
	'Africa/Kigali',
	'Africa/Kinshasa',
	'Africa/Lagos',
	'Africa/Libreville',
	'Africa/Lome',
	'Africa/Luanda',
	'Africa/Lubumbashi',
	'Africa/Lusaka',
	'Africa/Malabo',
	'Africa/Maputo',
	'Africa/Maseru',
	'Africa/Mbabane',
	'Africa/Mogadishu',
	'Africa/Monrovia',
	'Africa/Nairobi',
	'Africa/Ndjamena',
	'Africa/Niamey',
	'Africa/Nouakchott',
	'Africa/Ouagadougou',
	'Africa/Porto-Novo',
	'Africa/Sao_Tome',
	'Africa/Tripoli',
	'Africa/Tunis',
	'Africa/Windhoek',
	'America/Adak',
	'America/Anchorage',
	'America/Anguilla',
	'America/Antigua',
	'America/Araguaina',
	'America/Argentina/Buenos_Aires',
	'America/Argentina/Catamarca',
	'America/Argentina/Cordoba',
	'America/Argentina/Jujuy',
	'America/Argentina/La_Rioja',
	'America/Argentina/Mendoza',
	'America/Argentina/Rio_Gallegos',
	'America/Argentina/Salta',
	'America/Argentina/San_Juan',
	'America/Argentina/San_Luis',
	'America/Argentina/Tucuman',
	'America/Argentina/Ushuaia',
	'America/Aruba',
	'America/Asuncion',
	'America/Atikokan',
	'America/Bahia',
	'America/Bahia_Banderas',
	'America/Barbados',
	'America/Belem',
	'America/Belize',
	'America/Blanc-Sablon',
	'America/Boa_Vista',
	'America/Bogota',
	'America/Boise',
	'America/Buenos_Aires',
	'America/Cambridge_Bay',
	'America/Campo_Grande',
	'America/Cancun',
	'America/Caracas',
	'America/Catamarca',
	'America/Cayenne',
	'America/Cayman',
	'America/Chicago',
	'America/Chihuahua',
	'America/Ciudad_Juarez',
	'America/Coral_Harbour',
	'America/Cordoba',
	'America/Costa_Rica',
	'America/Coyhaique',
	'America/Creston',
	'America/Cuiaba',
	'America/Curacao',
	'America/Danmarkshavn',
	'America/Dawson',
	'America/Dawson_Creek',
	'America/Denver',
	'America/Detroit',
	'America/Dominica',
	'America/Edmonton',
	'America/Eirunepe',
	'America/El_Salvador',
	'America/Fort_Nelson',
	'America/Fortaleza',
	'America/Glace_Bay',
	'America/Godthab',
	'America/Goose_Bay',
	'America/Grand_Turk',
	'America/Grenada',
	'America/Guadeloupe',
	'America/Guatemala',
	'America/Guayaquil',
	'America/Guyana',
	'America/Halifax',
	'America/Havana',
	'America/Hermosillo',
	'America/Indiana/Indianapolis',
	'America/Indiana/Knox',
	'America/Indiana/Marengo',
	'America/Indiana/Petersburg',
	'America/Indiana/Tell_City',
	'America/Indiana/Vevay',
	'America/Indiana/Vincennes',
	'America/Indiana/Winamac',
	'America/Indianapolis',
	'America/Inuvik',
	'America/Iqaluit',
	'America/Jamaica',
	'America/Jujuy',
	'America/Juneau',
	'America/Kentucky/Louisville',
	'America/Kentucky/Monticello',
	'America/Kralendijk',
	'America/La_Paz',
	'America/Lima',
	'America/Los_Angeles',
	'America/Louisville',
	'America/Lower_Princes',
	'America/Maceio',
	'America/Managua',
	'America/Manaus',
	'America/Marigot',
	'America/Martinique',
	'America/Matamoros',
	'America/Mazatlan',
	'America/Mendoza',
	'America/Menominee',
	'America/Merida',
	'America/Metlakatla',
	'America/Mexico_City',
	'America/Miquelon',
	'America/Moncton',
	'America/Monterrey',
	'America/Montevideo',
	'America/Montserrat',
	'America/Nassau',
	'America/New_York',
	'America/Nome',
	'America/Noronha',
	'America/North_Dakota/Beulah',
	'America/North_Dakota/Center',
	'America/North_Dakota/New_Salem',
	'America/Nuuk',
	'America/Ojinaga',
	'America/Panama',
	'America/Paramaribo',
	'America/Phoenix',
	'America/Port-au-Prince',
	'America/Port_of_Spain',
	'America/Porto_Velho',
	'America/Puerto_Rico',
	'America/Punta_Arenas',
	'America/Rankin_Inlet',
	'America/Recife',
	'America/Regina',
	'America/Resolute',
	'America/Rio_Branco',
	'America/Santarem',
	'America/Santiago',
	'America/Santo_Domingo',
	'America/Sao_Paulo',
	'America/Scoresbysund',
	'America/Sitka',
	'America/St_Barthelemy',
	'America/St_Johns',
	'America/St_Kitts',
	'America/St_Lucia',
	'America/St_Thomas',
	'America/St_Vincent',
	'America/Swift_Current',
	'America/Tegucigalpa',
	'America/Thule',
	'America/Tijuana',
	'America/Toronto',
	'America/Tortola',
	'America/Vancouver',
	'America/Whitehorse',
	'America/Winnipeg',
	'America/Yakutat',
	'Antarctica/Casey',
	'Antarctica/Davis',
	'Antarctica/DumontDUrville',
	'Antarctica/Macquarie',
	'Antarctica/Mawson',
	'Antarctica/McMurdo',
	'Antarctica/Palmer',
	'Antarctica/Rothera',
	'Antarctica/Syowa',
	'Antarctica/Troll',
	'Antarctica/Vostok',
	'Arctic/Longyearbyen',
	'Asia/Aden',
	'Asia/Almaty',
	'Asia/Amman',
	'Asia/Anadyr',
	'Asia/Aqtau',
	'Asia/Aqtobe',
	'Asia/Ashgabat',
	'Asia/Atyrau',
	'Asia/Baghdad',
	'Asia/Bahrain',
	'Asia/Baku',
	'Asia/Bangkok',
	'Asia/Barnaul',
	'Asia/Beirut',
	'Asia/Bishkek',
	'Asia/Brunei',
	'Asia/Calcutta',
	'Asia/Chita',
	'Asia/Colombo',
	'Asia/Damascus',
	'Asia/Dhaka',
	'Asia/Dili',
	'Asia/Dubai',
	'Asia/Dushanbe',
	'Asia/Famagusta',
	'Asia/Gaza',
	'Asia/Hebron',
	'Asia/Ho_Chi_Minh',
	'Asia/Hong_Kong',
	'Asia/Hovd',
	'Asia/Irkutsk',
	'Asia/Jakarta',
	'Asia/Jayapura',
	'Asia/Jerusalem',
	'Asia/Kabul',
	'Asia/Kamchatka',
	'Asia/Karachi',
	'Asia/Katmandu',
	'Asia/Kathmandu',
	'Asia/Khandyga',
	'Asia/Kolkata',
	'Asia/Krasnoyarsk',
	'Asia/Kuala_Lumpur',
	'Asia/Kuching',
	'Asia/Kuwait',
	'Asia/Macau',
	'Asia/Magadan',
	'Asia/Makassar',
	'Asia/Manila',
	'Asia/Muscat',
	'Asia/Nicosia',
	'Asia/Novokuznetsk',
	'Asia/Novosibirsk',
	'Asia/Omsk',
	'Asia/Oral',
	'Asia/Phnom_Penh',
	'Asia/Pontianak',
	'Asia/Pyongyang',
	'Asia/Qatar',
	'Asia/Qostanay',
	'Asia/Qyzylorda',
	'Asia/Rangoon',
	'Asia/Riyadh',
	'Asia/Saigon',
	'Asia/Sakhalin',
	'Asia/Samarkand',
	'Asia/Seoul',
	'Asia/Shanghai',
	'Asia/Singapore',
	'Asia/Srednekolymsk',
	'Asia/Taipei',
	'Asia/Tashkent',
	'Asia/Tbilisi',
	'Asia/Tehran',
	'Asia/Thimphu',
	'Asia/Tokyo',
	'Asia/Tomsk',
	'Asia/Ulaanbaatar',
	'Asia/Urumqi',
	'Asia/Ust-Nera',
	'Asia/Vientiane',
	'Asia/Vladivostok',
	'Asia/Yakutsk',
	'Asia/Yangon',
	'Asia/Yekaterinburg',
	'Asia/Yerevan',
	'Atlantic/Azores',
	'Atlantic/Bermuda',
	'Atlantic/Canary',
	'Atlantic/Cape_Verde',
	'Atlantic/Faeroe',
	'Atlantic/Madeira',
	'Atlantic/Reykjavik',
	'Atlantic/South_Georgia',
	'Atlantic/St_Helena',
	'Atlantic/Stanley',
	'Australia/Adelaide',
	'Australia/Brisbane',
	'Australia/Broken_Hill',
	'Australia/Darwin',
	'Australia/Eucla',
	'Australia/Hobart',
	'Australia/Lindeman',
	'Australia/Lord_Howe',
	'Australia/Melbourne',
	'Australia/Perth',
	'Australia/Sydney',
	'Etc/GMT+1',
	'Etc/GMT+10',
	'Etc/GMT+11',
	'Etc/GMT+12',
	'Etc/GMT+2',
	'Etc/GMT+3',
	'Etc/GMT+4',
	'Etc/GMT+5',
	'Etc/GMT+6',
	'Etc/GMT+7',
	'Etc/GMT+8',
	'Etc/GMT+9',
	'Etc/GMT-1',
	'Etc/GMT-10',
	'Etc/GMT-11',
	'Etc/GMT-12',
	'Etc/GMT-13',
	'Etc/GMT-14',
	'Etc/GMT-2',
	'Etc/GMT-3',
	'Etc/GMT-4',
	'Etc/GMT-5',
	'Etc/GMT-6',
	'Etc/GMT-7',
	'Etc/GMT-8',
	'Etc/GMT-9',
	'Europe/Amsterdam',
	'Europe/Andorra',
	'Europe/Astrakhan',
	'Europe/Athens',
	'Europe/Belgrade',
	'Europe/Berlin',
	'Europe/Bratislava',
	'Europe/Brussels',
	'Europe/Bucharest',
	'Europe/Budapest',
	'Europe/Busingen',
	'Europe/Chisinau',
	'Europe/Copenhagen',
	'Europe/Dublin',
	'Europe/Gibraltar',
	'Europe/Guernsey',
	'Europe/Helsinki',
	'Europe/Isle_of_Man',
	'Europe/Istanbul',
	'Europe/Jersey',
	'Europe/Kaliningrad',
	'Europe/Kiev',
	'Europe/Kirov',
	'Europe/Kyiv',
	'Europe/Lisbon',
	'Europe/Ljubljana',
	'Europe/London',
	'Europe/Luxembourg',
	'Europe/Madrid',
	'Europe/Malta',
	'Europe/Mariehamn',
	'Europe/Minsk',
	'Europe/Monaco',
	'Europe/Moscow',
	'Europe/Oslo',
	'Europe/Paris',
	'Europe/Podgorica',
	'Europe/Prague',
	'Europe/Riga',
	'Europe/Rome',
	'Europe/Samara',
	'Europe/San_Marino',
	'Europe/Sarajevo',
	'Europe/Saratov',
	'Europe/Simferopol',
	'Europe/Skopje',
	'Europe/Sofia',
	'Europe/Stockholm',
	'Europe/Tallinn',
	'Europe/Tirane',
	'Europe/Ulyanovsk',
	'Europe/Vaduz',
	'Europe/Vatican',
	'Europe/Vienna',
	'Europe/Vilnius',
	'Europe/Volgograd',
	'Europe/Warsaw',
	'Europe/Zagreb',
	'Europe/Zurich',
	'Indian/Antananarivo',
	'Indian/Chagos',
	'Indian/Christmas',
	'Indian/Cocos',
	'Indian/Comoro',
	'Indian/Kerguelen',
	'Indian/Mahe',
	'Indian/Maldives',
	'Indian/Mauritius',
	'Indian/Mayotte',
	'Indian/Reunion',
	'Pacific/Apia',
	'Pacific/Auckland',
	'Pacific/Bougainville',
	'Pacific/Chatham',
	'Pacific/Chuuk',
	'Pacific/Easter',
	'Pacific/Efate',
	'Pacific/Enderbury',
	'Pacific/Fakaofo',
	'Pacific/Fiji',
	'Pacific/Funafuti',
	'Pacific/Galapagos',
	'Pacific/Gambier',
	'Pacific/Guadalcanal',
	'Pacific/Guam',
	'Pacific/Honolulu',
	'Pacific/Kanton',
	'Pacific/Kiritimati',
	'Pacific/Kosrae',
	'Pacific/Kwajalein',
	'Pacific/Majuro',
	'Pacific/Marquesas',
	'Pacific/Midway',
	'Pacific/Nauru',
	'Pacific/Niue',
	'Pacific/Norfolk',
	'Pacific/Noumea',
	'Pacific/Pago_Pago',
	'Pacific/Palau',
	'Pacific/Pitcairn',
	'Pacific/Ponape',
	'Pacific/Pohnpei',
	'Pacific/Port_Moresby',
	'Pacific/Rarotonga',
	'Pacific/Saipan',
	'Pacific/Tahiti',
	'Pacific/Tarawa',
	'Pacific/Tongatapu',
	'Pacific/Truk',
	'Pacific/Wake',
	'Pacific/Wallis'
];

const KNOWN_TIMEZONES = new Set(VALID_TIMEZONES);

/** Whether the server knows ``zone``, so a visit may record it (anything else it ignores or refuses). */
export function isKnownTimezone(zone: string | null | undefined): boolean {
	return Boolean(zone && KNOWN_TIMEZONES.has(zone));
}
