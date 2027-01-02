import type { CollectionItineraryItem } from '#lib/types.js';
import {
	bookedEnd,
	bookedStart,
	clockValue,
	daysBetween,
	nightOf,
	type PlanObject,
	type PlanObjectType,
	type PlanRow
} from './plan.js';

type Placement = Pick<
	CollectionItineraryItem,
	'day_index' | 'span_end_index' | 'start_time' | 'end_time'
>;

/** What a stay or an overnight journey does on one day of the plan. `clock` is HH:MM, or ''. */
export type BookingMark =
	| { kind: 'check_in' | 'check_out' | 'departs' | 'arrives'; clock: string; abbrev: string | null }
	| { kind: 'night'; n: number; of: number };

/** Nights of a stay on the plan: its own dates decide, or else the days it was given. */
function stayNights(record: PlanObject | null | undefined, item: Placement): number {
	const from = bookedStart('lodging', record);
	const to = bookedEnd('lodging', record);
	if (from && to) return daysBetween(from.date, to.date);
	return item.span_end_index && item.day_index ? item.span_end_index - item.day_index + 1 : 0;
}

/** The plan day a stay is checked out of: the one after its last night. Null when not known. */
export function checkoutDay(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined,
	item: Placement | null | undefined
): number | null {
	if (type !== 'lodging' || !item?.day_index || stayNights(record, item) < 1) return null;
	return (item.span_end_index ?? item.day_index) + 1;
}

/**
 * How a stay or an overnight journey reads on plan day `dayIndex`: check in, a night in between,
 * check out; or departs and arrives. Null for anything within one day.
 */
export function bookingMark(
	type: PlanObjectType | null | undefined,
	record: PlanObject | null | undefined,
	item: Placement | null | undefined,
	dayIndex: number | null | undefined
): BookingMark | null {
	if (!item?.day_index || !dayIndex) return null;
	const last = item.span_end_index ?? item.day_index;
	const from = bookedStart(type, record);
	const to = bookedEnd(type, record);
	const starts = {
		clock: clockValue(item.start_time) || from?.clock || '',
		abbrev: item.start_time ? null : (from?.abbrev ?? null)
	};
	const ends = {
		clock: clockValue(item.end_time) || to?.clock || '',
		abbrev: item.end_time ? null : (to?.abbrev ?? null)
	};
	if (type === 'lodging') {
		const out = checkoutDay(type, record, item);
		if (out === null) return null;
		if (dayIndex === item.day_index) return { kind: 'check_in', ...starts };
		if (dayIndex === out) return { kind: 'check_out', ...ends };
		const night = nightOf(type, record, item.day_index, dayIndex);
		return {
			kind: 'night',
			n: night?.n ?? dayIndex - item.day_index + 1,
			of: night?.of ?? last - item.day_index + 1
		};
	}
	if (type === 'transportation' && last > item.day_index) {
		if (dayIndex === item.day_index) return { kind: 'departs', ...starts };
		if (dayIndex === last) return { kind: 'arrives', ...ends };
	}
	return null;
}

/** When a row happens on its day. A hotel has none: checking in at 3 PM does not order the day. */
function rowClock(row: PlanRow): string {
	if (!row.item || row.type === 'lodging') return '';
	return clockValue(row.item.start_time) || bookedStart(row.type, row.object)?.clock || '';
}

/** The day's rows with the timed ones in time order. Rows without a time keep their place. */
export function sortedByTime(rows: PlanRow[]): PlanRow[] {
	const timed = rows
		.filter((row) => rowClock(row))
		.sort((a, b) => rowClock(a).localeCompare(rowClock(b)));
	return rows.map((row) => (rowClock(row) ? timed.shift()! : row));
}

export function outOfTimeOrder(rows: PlanRow[]): boolean {
	return sortedByTime(rows).some((row, index) => row !== rows[index]);
}
