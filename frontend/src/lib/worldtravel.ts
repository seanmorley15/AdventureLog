import { goto } from '$app/navigation';
import { addToast } from '#lib/toasts.js';

/**
 * The message for a visit that could not be saved or removed.
 *
 * A 409 carries the reason from the server, such as a place that is marked visited from another
 * country's page. Any other failure gets the generic message.
 */
export async function visitFailureMessage(res: Response, fallback: string): Promise<string> {
	if (res.status !== 409) return fallback;
	const body = await res.json().catch(() => null);
	return typeof body?.detail === 'string' ? body.detail : fallback;
}

/** One of your visits that keeps a region or city marked visited. */
export type ExplainingVisit = { location: string; date: string | null; url: string };

/**
 * The visit that keeps a region or city marked, when that is why unmarking it was refused (a 409
 * `region_has_visits` or `city_has_visits`). It stays marked while the visit does. Reads a copy of
 * the body, so `visitFailureMessage` can still read it.
 */
export async function explainingVisit(res: Response): Promise<ExplainingVisit | null> {
	if (res.status !== 409) return null;
	const body = await res
		.clone()
		.json()
		.catch(() => null);
	if (body?.code !== 'region_has_visits' && body?.code !== 'city_has_visits') return null;
	const visit = Array.isArray(body.visits) ? body.visits[0] : null;
	return visit && typeof visit.url === 'string' && typeof visit.location === 'string'
		? visit
		: null;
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
export function toastExplainingVisit(visit: ExplainingVisit, translate: Translate) {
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
