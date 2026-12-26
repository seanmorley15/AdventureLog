import type { PersonSummary } from '#lib/components/collections/discussion/PersonAvatar.svelte';
import type { TravelerLike, Visit } from '#lib/types.js';

/** A traveler's full name, or their username when they have not set one. */
export function travelerName(traveler: TravelerLike): string {
	const full = [traveler.first_name, traveler.last_name].filter(Boolean).join(' ').trim();
	return full || traveler.username;
}

/** A traveler as the shared avatar component wants them. */
export function travelerPerson(traveler: TravelerLike): PersonSummary {
	return {
		name: travelerName(traveler),
		username: traveler.username,
		profile_pic: traveler.profile_pic ?? null
	};
}

/** Whether you are the only traveler left on the visit, so leaving it deletes it. Unknown is false. */
export async function aloneOnVisit(visitId: string): Promise<boolean> {
	try {
		const response = await fetch(`/api/visits/${visitId}/`);
		if (!response.ok) return false;
		const visit = (await response.json()) as Visit;
		return Boolean(visit.travelers && visit.travelers.length <= 1);
	} catch {
		// Unknown: the server still answers.
		return false;
	}
}
