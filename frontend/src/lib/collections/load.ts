import type { Collection, Location } from '#lib/types.js';

/**
 * A collection with more locations than this opens without them, and the page reads them a part at a
 * time (`locationPages`): thousands at once are more than the web server can hold or the API can
 * answer in time.
 */
export const MAX_LOCATIONS_AT_ONCE = 300;
const PAGE_SIZE = 200;

/** Whether a collection that was just read came without its locations. */
export function locationsLeftOut(
	collection: Pick<Collection, 'locations' | 'location_count'>
): boolean {
	return !collection.locations?.length && (collection.location_count ?? 0) > 0;
}

/** Every location of a collection, a page at a time. Throws when a page cannot be read. */
export async function* locationPages(
	id: string,
	query: Record<string, string> = {}
): AsyncGenerator<Location[]> {
	let count = 0;
	for (let page = 1; ; page++) {
		const params = new URLSearchParams({
			...query,
			page: String(page),
			page_size: String(PAGE_SIZE)
		});
		const res = await fetch(`/api/collections/${id}/locations/?${params}`);
		// The last page is gone once enough were taken out: go back, which finds what moved.
		if (res.status === 404 && page > 1) {
			page -= 2;
			continue;
		}
		if (!res.ok) throw new Error(`Locations could not be read (${res.status})`);
		const data = (await res.json()) as { count: number; next: string | null; results: Location[] };
		yield data.results;
		// One was taken out meanwhile, which moved another to the page before: read that page again.
		if (data.count < count) page = Math.max(0, page - 2);
		else if (!data.next) return;
		count = data.count;
	}
}

/** `current` with `rows` added, each replacing the one with its id. */
export function mergeLocations(current: Location[], rows: Location[]): Location[] {
	const fresh = new Map(rows.map((row) => [String(row.id), row]));
	const merged = current.map((location) => {
		const row = fresh.get(String(location.id));
		if (row) fresh.delete(String(location.id));
		return row ?? location;
	});
	return [...merged, ...fresh.values()];
}

/** A whole collection, however long, or null when it cannot be read. */
export async function readCollection(
	id: string,
	query: Record<string, string> = {}
): Promise<Collection | null> {
	try {
		const params = new URLSearchParams({ ...query, locations: 'false' });
		const res = await fetch(`/api/collections/${id}/?${params}`);
		if (!res.ok) return null;
		const collection = (await res.json()) as Collection;
		if (locationsLeftOut(collection)) {
			for await (const rows of locationPages(id, query)) {
				collection.locations = mergeLocations(collection.locations, rows);
			}
		}
		return collection;
	} catch {
		return null;
	}
}
