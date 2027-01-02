import type { RatingSummary } from '#lib/types.js';

/**
 * The rating a location shows: the server's ``rating_summary`` (the average of the visit ratings the
 * reader may see, else the location's own), or ``rating`` on a payload without one.
 */
export function shownRating(location: {
	rating?: number | null;
	rating_summary?: Pick<RatingSummary, 'average'> | null;
}): number | null {
	return location.rating_summary ? location.rating_summary.average : (location.rating ?? null);
}

/** How many rated visits the shown rating averages; 0 when it is the location's own rating. */
export function ratedVisitCount(location: {
	rating_summary?: Pick<RatingSummary, 'count'> | null;
}): number {
	return location.rating_summary?.count ?? 0;
}
