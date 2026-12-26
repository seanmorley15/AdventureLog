import type { SlimCollection } from '../types';

type Timed = Pick<SlimCollection, 'id' | 'status' | 'start_date'>;

/** Every trip happening now, then the two that start soonest. */
export function nowAndNext<T extends Timed>(collections: T[]): T[] {
	const soonest = (status: string) =>
		collections
			.filter((collection) => collection.status === status)
			.sort((a, b) => (a.start_date ?? '').localeCompare(b.start_date ?? ''));
	return [...soonest('in_progress'), ...soonest('upcoming').slice(0, 2)];
}

/** The page's collections with the trips happening now or next, which may sit on another page. */
export function withLeads<T extends Timed>(leads: T[], page: T[]): T[] {
	const ids = new Set(leads.map((lead) => lead.id));
	return [...leads, ...page.filter((collection) => !ids.has(collection.id))];
}
