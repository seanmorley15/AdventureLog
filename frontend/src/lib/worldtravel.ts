import { goto } from '$app/navigation';
import { addToast } from '#lib/toasts.js';
import type { Country } from '#lib/types.js';

/** One of your visits that keeps a region or city marked visited. */
export type ExplainingVisit = { location: string; date: string | null; url: string };

/**
 * Tell the person why marking or unmarking a region or city failed. A 409 carries the reason: a
 * visit of theirs keeps it marked (`region_has_visits` or `city_has_visits`, Q22), shown with a
 * link to that visit, or another reason in words, such as a place marked from another country's
 * page. Any other failure gets ``fallback``.
 */
export async function toastVisitFailure(res: Response, fallback: string, translate: Translate) {
	const body = res.status === 409 ? await res.json().catch(() => null) : null;
	const visit = Array.isArray(body?.visits) ? body.visits[0] : null;
	if (
		(body?.code === 'region_has_visits' || body?.code === 'city_has_visits') &&
		typeof visit?.url === 'string' &&
		typeof visit?.location === 'string'
	) {
		toastExplainingVisit(visit, translate);
		return;
	}
	addToast('error', typeof body?.detail === 'string' ? body.detail : fallback);
}

/** A visit's first day (`YYYY-MM-DD`) as the reader writes dates; the day itself, never shifted by a zone. */
export function visitDayLabel(date: string | null): string {
	if (!date) return '';
	const day = new Date(`${date}T00:00:00Z`);
	if (Number.isNaN(day.getTime())) return date;
	return day.toLocaleDateString(undefined, { timeZone: 'UTC', dateStyle: 'medium' });
}

type Translate = (id: string, options?: { values?: Record<string, string> }) => string;

/**
 * Tell the person a region or city stays marked because of their visit (Q22), with a button that
 * opens the visit's location.
 */
function toastExplainingVisit(visit: ExplainingVisit, translate: Translate) {
	addToast(
		'info',
		translate('worldtravel.marked_because_of_visit', {
			values: { location: visit.location, date: visitDayLabel(visit.date) }
		}),
		undefined,
		{ label: translate('worldtravel.open_visit'), run: () => goto(visit.url) }
	);
}

/** A name reduced to its letters and digits, without accents or case, to tell whether two spellings are one. */
function plain(value: string): string {
	return value
		.normalize('NFKD')
		.replace(/[\u0300-\u036f]/g, '')
		.toLowerCase()
		.replace(/[^\p{L}\p{N}]/gu, '');
}

/**
 * The name a place has in its own language, when that is not just the English name again.
 *
 * "Åland" for "Aland Islands" is shown, and "Jersey" for "Jersey" is not.
 */
export function localName(name: string, native?: string | null): string | null {
	const local = native?.trim();
	if (!local) return null;
	return plain(local) === plain(name) ? null : local;
}

/** Whether a search term is found in a place's name or in its name in its own language. */
export function matchesName(term: string, name: string, native?: string | null): boolean {
	const wanted = term.toLowerCase();
	return name.toLowerCase().includes(wanted) || (native ?? '').toLowerCase().includes(wanted);
}

/** How many rows a list starts with, and how many "Show more" adds. */
export const ROWS = 30;

/** How much of a country was visited. A country without regions cannot be complete. */
export function countryStatus(
	country: Pick<Country, 'num_visits' | 'num_regions'>
): 'none' | 'partial' | 'complete' {
	if (country.num_visits === 0) return 'none';
	return country.num_visits >= country.num_regions ? 'complete' : 'partial';
}

/** Countries by part of the world, both in alphabetical order. Those without one come last, as `other`. */
export function groupBySubregion(
	countries: Country[],
	other: string
): { name: string; countries: Country[] }[] {
	const groups = new Map<string, Country[]>();
	for (const country of countries) {
		const name = country.subregion || '';
		groups.set(name, [...(groups.get(name) ?? []), country]);
	}
	return [...groups]
		.sort(([a], [b]) => Number(!a) - Number(!b) || a.localeCompare(b))
		.map(([name, members]) => ({
			name: name || other,
			countries: members.toSorted((a, b) => a.name.localeCompare(b.name))
		}));
}

type Mappable = { latitude: number | string | null; longitude: number | string | null };

/** The items that have a position, as points for the map. (0, 0) is how a missing one was stored. */
export function toPoints<T extends Mappable, P>(items: T[], properties: (item: T) => P) {
	return {
		type: 'FeatureCollection' as const,
		features: items.flatMap((item) => {
			if (item.latitude === null || item.longitude === null) return [];
			const at: [number, number] = [Number(item.longitude), Number(item.latitude)];
			if (!at.every(Number.isFinite) || (at[0] === 0 && at[1] === 0)) return [];
			return [
				{
					type: 'Feature' as const,
					geometry: { type: 'Point' as const, coordinates: at },
					properties: properties(item)
				}
			];
		})
	};
}
