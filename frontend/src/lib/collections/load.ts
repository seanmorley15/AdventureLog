import type { Collection, Location } from '#lib/types.js';

/**
 * A collection with more locations than this opens without them, and the page reads them a part at a
 * time (`locationPages`): thousands at once are more than the web server can hold or the API can
 * answer in time.
 */
export const MAX_LOCATIONS_AT_ONCE = 300;
const PAGE = 200;

/** Whether a collection that was just read came without its locations. */
export function locationsLeftOut(
	collection: Pick<Collection, 'locations' | 'location_count'>
): boolean {
	return !collection.locations?.length && (collection.location_count ?? 0) > 0;
}

/** Every location of a collection, a part at a time. Throws when a part cannot be read. */
export async function* locationPages(
	id: string,
	query: Record<string, string> = {}
): AsyncGenerator<Location[]> {
	for (let offset = 0; ; offset += PAGE) {
		const params = new URLSearchParams({ ...query, limit: String(PAGE), offset: String(offset) });
		const res = await fetch(`/api/collections/${id}/locations/?${params}`);
		if (!res.ok) throw new Error(`Locations could not be read (${res.status})`);
		const rows = (await res.json()) as Location[];
		if (rows.length) yield rows;
		if (rows.length < PAGE) return;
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
		const params = new URLSearchParams({ ...query, max_locations: String(MAX_LOCATIONS_AT_ONCE) });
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
