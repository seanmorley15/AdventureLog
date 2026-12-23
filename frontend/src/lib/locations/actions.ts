import { canUnlinkPlace, markableToday } from '#lib/collections/plan.js';
import type { Collection, Location, User } from '#lib/types.js';

/**
 * What someone can do with a location from its card, the location page and the drawer, in menu
 * order. `share` is Share externally (the share image); `remove_from_collection` takes it out of
 * `ctx.collection`. Plan-row actions (change day, remove from the plan) stay with the plan.
 */
export type LocationAction =
	| 'mark_visited'
	| 'edit'
	| 'manage_visits'
	| 'duplicate'
	| 'remove_from_collection'
	| 'add_to_collection'
	| 'copy_link'
	| 'share'
	| 'delete';

export type LocationActionContext = {
	user: Pick<User, 'uuid'> | null;
	/** The collection the location is shown in, if any. */
	collection?: Collection | null;
	/** Today (YYYY-MM-DD) for Mark visited; the device's day when left out. */
	today?: string;
};

/** You already have a visit that covers ``today``. */
function wentOn(loc: Location, today: string): boolean {
	return (loc.visits ?? []).some((visit) => {
		const start = visit.start_date?.split('T')[0];
		const end = (visit.end_date || visit.start_date)?.split('T')[0];
		return visit.you_went && start && end && start <= today && today <= end;
	});
}

export function locationActions(loc: Location, ctx: LocationActionContext): LocationAction[] {
	const me = ctx.user?.uuid ?? null;
	const collection = ctx.collection ?? null;
	const isOwner = Boolean(me) && loc.user?.uuid === me;
	// Owner, or an editor of a collection holding it (the server's `can_edit`).
	const canEdit = loc.can_edit ?? isOwner;
	// A folder has no plan: its editors mark a location visited today from its card.
	const canMarkVisited =
		collection?.type === 'folder' &&
		Boolean(collection.audience?.can_edit) &&
		Boolean(me) &&
		!wentOn(loc, ctx.today ?? markableToday(null));

	const shown: [LocationAction, boolean][] = [
		['mark_visited', canMarkVisited],
		['edit', canEdit],
		['manage_visits', canEdit],
		['duplicate', isOwner],
		[
			'remove_from_collection',
			Boolean(collection) && canUnlinkPlace(collection, { object: loc }, me)
		],
		['add_to_collection', isOwner],
		['copy_link', Boolean(loc.is_public)],
		['share', isOwner],
		['delete', isOwner || Boolean(loc.can_delete)]
	];
	return shown.filter(([, ok]) => ok).map(([action]) => action);
}
