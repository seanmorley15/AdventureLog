import { rememberedOnTrip, rememberTravelers } from './plan.js';

// Bumped on every save, so each row's "With … · Change" follows picks made on another row.
let revision = $state(0);

/** Save the picks for this user's next Log visit on this trip, and tell every reader. */
export function rememberPicks(
	collectionId: string,
	userUuid: string | null,
	uuids: string[]
): void {
	rememberTravelers(collectionId, userUuid, uuids);
	revision += 1;
}

/** The remembered picks still on the trip; reactive inside ``$derived`` across rows. */
export function rememberedPicks(
	collectionId: string,
	collaboratorUuids: string[],
	userUuid: string | null
): string[] {
	void revision;
	return rememberedOnTrip(collectionId, collaboratorUuids, userUuid);
}
