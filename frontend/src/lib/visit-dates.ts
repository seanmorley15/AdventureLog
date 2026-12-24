import { DateTime } from 'luxon';

// Helper to check if a given date string represents UTC midnight (all-day)
export function isAllDay(dateStr: string): boolean {
	if (!dateStr || !dateStr.includes('T')) return false;
	return /^T00:00:00(\.0+)?(Z|[+-]00:00)?$/.test(dateStr.slice(10));
}

// Legacy itinerary visits stored end-of-day timestamps for all-day events.
export function isAllDayEnd(dateStr: string): boolean {
	if (!dateStr || !dateStr.includes('T')) return false;
	return /^T23:59:59(\.\d+)?(Z|[+-]00:00)?$/.test(dateStr.slice(10));
}

/** A visit is all-day when it starts at UTC midnight and ends unset, at UTC midnight or at 23:59:59 UTC. */
export function isVisitAllDay(startDate: string, endDate?: string | null): boolean {
	if (!isAllDay(startDate)) return false;
	if (!endDate) return true;
	return isAllDay(endDate) || isAllDayEnd(endDate);
}

/**
 * The first and last calendar dates (YYYY-MM-DD) of a visit, as the server's ``visit_local_dates``
 * reads them: an all-day visit (``isVisitAllDay``) is its UTC dates; a timed one is read in its own
 * zone, or in UTC without a zone it can use. A 7 PM visit in New York (00:00 UTC) is on its New York
 * date. The last is the first when it has no end.
 */
export function visitLocalDates(visit: {
	start_date: string | null | undefined;
	end_date?: string | null;
	timezone?: string | null;
}): { start: string | null; end: string | null } {
	const { start_date: start, end_date: end, timezone } = visit;
	if (!start) return { start: null, end: null };
	if (isVisitAllDay(start, end)) {
		const first = start.split('T')[0];
		return { start: first, end: end ? end.split('T')[0] : first };
	}
	const read = (value: string): string => {
		const instant = DateTime.fromISO(value, { zone: 'utc' });
		if (!instant.isValid) return value.split('T')[0];
		const local = timezone ? instant.setZone(timezone) : instant;
		return (local.isValid ? local : instant).toISODate() ?? value.split('T')[0];
	};
	const first = read(start);
	return { start: first, end: end ? read(end) : first };
}

/** Whether ``day`` (YYYY-MM-DD) is one of the visit's local dates (``visitLocalDates``). */
export function visitCoversDay(visit: Parameters<typeof visitLocalDates>[0], day: string): boolean {
	const { start, end } = visitLocalDates(visit);
	return Boolean(start && end && start <= day && day <= end);
}

/** "Jun 1, 2026" or "Jun 1, 2026 – Jun 3, 2026" from date-only strings, in ``lang``. */
export function visitDateRange(
	start: string | null | undefined,
	end: string | null | undefined,
	lang?: string
): string {
	if (!start) return '';
	if (!end || end === start) return dayLabel(start, lang);
	return `${dayLabel(start, lang)} – ${dayLabel(end, lang)}`;
}

function dayLabel(value: string, lang?: string): string {
	const [y, m, d] = value.slice(0, 10).split('-').map(Number);
	const options: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' };
	try {
		return new Date(y, m - 1, d).toLocaleDateString(lang, options);
	} catch {
		// A malformed tag makes Intl throw: then the runtime's default.
		return new Date(y, m - 1, d).toLocaleDateString(undefined, options);
	}
}

/**
 * Whether a visit has started, as the server's ``has_started`` says: its first local date
 * (``visitLocalDates``) is today or earlier in its own zone, or in UTC without a usable one.
 */
export function visitHasStarted(
	visit: {
		start_date: string | null | undefined;
		end_date?: string | null;
		timezone?: string | null;
	},
	now: Date = new Date()
): boolean {
	const start = visitLocalDates(visit).start;
	if (!start) return false;
	const utc = DateTime.fromJSDate(now, { zone: 'utc' });
	const local = visit.timezone ? utc.setZone(visit.timezone) : utc;
	const today = (local.isValid ? local : utc).toISODate();
	return Boolean(today && start <= today);
}
