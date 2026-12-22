import type { Activity } from '#lib/types.js';

/**
 * Whether a day or Ideas activity's track is already drawn as its Log visit copy (one of `drawn`,
 * the ids of the activities on the map). The copy is the same track, so the day row is left out.
 * A copy that is not drawn (filtered out, or on a visit the viewer cannot see) leaves it in.
 */
export function drawnAsCopy(
	activity: Pick<Activity, 'promoted_activity'>,
	drawn: ReadonlySet<string>
): boolean {
	return Boolean(activity.promoted_activity && drawn.has(activity.promoted_activity));
}

/** `activities` without the day rows whose Log visit copy is among them (`drawnAsCopy`). */
export function withoutDrawnCopies<T extends Pick<Activity, 'id' | 'promoted_activity'>>(
	activities: T[]
): T[] {
	const drawn = new Set(activities.map((activity) => activity.id));
	return activities.filter((activity) => !drawnAsCopy(activity, drawn));
}
