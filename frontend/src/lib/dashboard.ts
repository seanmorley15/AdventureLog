import { daysBetween, tripToday } from './collections/plan';
import type { SlimCollection } from './types';

/** What the dashboard leads with. */
export type DashboardPhase =
	| { kind: 'active' | 'recent' | 'upcoming'; trip: SlimCollection }
	| { kind: 'idle' | 'new' };

/**
 * The trip happening now; else the one that just ended or the next one, whichever is nearer to
 * today; else a nudge to plan something, or the first steps for someone with nothing yet.
 */
export function dashboardPhase({
	active,
	recent,
	upcoming,
	locationCount,
	now = new Date()
}: {
	active: SlimCollection | null;
	recent: SlimCollection | null;
	upcoming: SlimCollection | null;
	locationCount: number;
	now?: Date;
}): DashboardPhase {
	if (active) return { kind: 'active', trip: active };
	const daysSince = recent ? daysBetween(recent.end_date, tripToday(recent.timezone, now)) : 0;
	const daysUntil = upcoming?.days_until_start ?? Infinity;
	if (recent && daysSince < daysUntil) return { kind: 'recent', trip: recent };
	if (upcoming) return { kind: 'upcoming', trip: upcoming };
	return { kind: locationCount > 0 ? 'idle' : 'new' };
}
