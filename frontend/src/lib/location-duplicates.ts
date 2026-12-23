import { apiErrorMessage } from '#lib/api/index.js';
import { linkLocationToCollection } from '#lib/collection-membership.js';
import type { DuplicateLocationMatch, Location } from '#lib/types.js';

export type DuplicateCheckInput = {
	name?: string | null;
	latitude?: number | null;
	longitude?: number | null;
	location?: string | null;
	excludeId?: string | null;
};

function toFiniteNumber(value: unknown): number | null {
	if (value === null || value === undefined || value === '') return null;
	const parsed = typeof value === 'number' ? value : Number(value);
	return Number.isFinite(parsed) ? parsed : null;
}

export function duplicateCheckFingerprint(input: DuplicateCheckInput): string {
	const lat = toFiniteNumber(input.latitude);
	const lng = toFiniteNumber(input.longitude);
	return JSON.stringify({
		name: (input.name || '').trim().toLowerCase(),
		location: (input.location || '').trim().toLowerCase(),
		latitude: lat === null ? null : Number(lat.toFixed(5)),
		longitude: lng === null ? null : Number(lng.toFixed(5)),
		excludeId: input.excludeId || null
	});
}

export function canCheckDuplicates(input: DuplicateCheckInput): boolean {
	const name = (input.name || '').trim();
	const lat = toFiniteNumber(input.latitude);
	const lng = toFiniteNumber(input.longitude);
	return name.length >= 3 || (lat !== null && lng !== null);
}

export async function checkDuplicateLocations(
	input: DuplicateCheckInput
): Promise<DuplicateLocationMatch[]> {
	if (!canCheckDuplicates(input)) return [];

	try {
		const res = await fetch('/api/locations/check-duplicates/', {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				name: (input.name || '').trim(),
				latitude: toFiniteNumber(input.latitude),
				longitude: toFiniteNumber(input.longitude),
				location: (input.location || '').trim() || null,
				exclude_id: input.excludeId || null
			})
		});

		if (!res.ok) return [];

		const data = await res.json();
		return Array.isArray(data?.matches) ? data.matches : [];
	} catch {
		return [];
	}
}

/** The trip a place is being added to, as the duplicate prompt needs it. */
export type DuplicateTrip = {
	id: string | number;
	name: string;
	locations?: Array<{ id: string | number }> | null;
	/** The owner's uuid. */
	user?: string | null;
	/** The members' uuids. */
	shared_with?: string[] | null;
};

/** The trip already holds the matched location (the prompt says so instead of offering to add it). */
export function inTrip(match: Pick<DuplicateLocationMatch, 'id'>, trip: DuplicateTrip): boolean {
	return (trip.locations ?? []).some((item) => String(item.id) === String(match.id));
}

/**
 * The server adds a location to a trip only when its owner owns the trip or is a member of it, so
 * the prompt offers adding a match only then. Your own match fits: you are adding to this trip.
 */
export function ownerFitsTrip(
	match: Pick<DuplicateLocationMatch, 'owner'>,
	trip: DuplicateTrip,
	me: string | null | undefined
): boolean {
	if (!match.owner) return false;
	return (
		match.owner === me || match.owner === trip.user || !!trip.shared_with?.includes(match.owner)
	);
}

/**
 * Link an existing location to a trip and return it, for the trip to show. Throws an Error with
 * the API's message when it refuses (translated for known codes), or an empty message when there is
 * none, so the caller shows its own translated text.
 */
export async function linkExistingLocation(
	locationId: string,
	collectionId: string | number
): Promise<Location> {
	const change = await linkLocationToCollection(locationId, String(collectionId));
	if (!change.ok) throw new Error(apiErrorMessage(change.error, ''));
	const detail = await fetch(`/api/locations/${locationId}/`);
	if (!detail.ok) throw new Error('');
	return (await detail.json()) as Location;
}
