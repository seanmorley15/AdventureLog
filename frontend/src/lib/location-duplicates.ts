import { apiErrorMessage } from '#lib/api/index.js';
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
};

/**
 * What the duplicate prompt offers for a match: add the existing location to the trip, unless the
 * trip already holds it (then the prompt says so instead).
 */
export function duplicateMatchActions(
	match: Pick<DuplicateLocationMatch, 'id'>,
	trip: DuplicateTrip | null | undefined
): { canAddToTrip: boolean; alreadyInTrip: boolean } {
	if (!trip) return { canAddToTrip: false, alreadyInTrip: false };
	const alreadyInTrip = (trip.locations ?? []).some((item) => String(item.id) === String(match.id));
	return { canAddToTrip: !alreadyInTrip, alreadyInTrip };
}

/**
 * Link an existing location to a trip and return it, for the trip to show. Throws an Error with
 * the API's own message when it refuses (for example, the location's owner is not in the trip), or
 * an empty message when there is none, so the caller shows its own translated text.
 */
export async function linkExistingLocation(
	locationId: string,
	collectionId: string | number
): Promise<Location> {
	const res = await fetch(`/api/locations/${locationId}/collections/${collectionId}/`, {
		method: 'POST'
	});
	if (!res.ok) {
		const data = await res.json().catch(() => null);
		throw new Error(apiErrorMessage(data, ''));
	}
	const detail = await fetch(`/api/locations/${locationId}/`);
	if (!detail.ok) throw new Error('');
	return (await detail.json()) as Location;
}
