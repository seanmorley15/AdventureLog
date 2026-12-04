import { travelerName } from '#lib/travelers.js';
import { fetchLocationDeletePreview } from '#lib/traveler-impact.js';
import type { TravelerLike } from '#lib/types.js';

/** What deleting a location needs to know about it. List cards leave ``visits`` out. */
export type DeletableLocation = {
	name: string;
	id: string;
	user?: { uuid?: string } | null;
	can_delete?: boolean;
	visits?: { travelers?: TravelerLike[] | null }[] | null;
};

/** Who keeps their own copy when a location is deleted, and what of others' goes with it. */
export type DeleteWarning = { names: string[]; othersUploads: number };

/**
 * Who would keep a copy if ``location`` were deleted. Whoever may delete it asks the server; if
 * that fails (or they may not), the travelers on its visits are named instead. Never names the
 * person deleting or the owner.
 */
export async function locationDeleteWarning(
	location: DeletableLocation,
	me: string | null
): Promise<DeleteWarning> {
	const isOther = (uuid: string) => uuid !== me && uuid !== location.user?.uuid;
	if (me && (location.user?.uuid === me || location.can_delete)) {
		try {
			const preview = await fetchLocationDeletePreview(location.id);
			return {
				names: preview.people_released.filter((person) => isOther(person.uuid)).map(travelerName),
				othersUploads: preview.others_uploads
			};
		} catch {
			// Fall back to the travelers on the visits it has.
		}
	}
	let visits = location.visits;
	if (!visits) {
		// List cards leave visits out, so ask for the full location before warning.
		try {
			const res = await fetch(`/api/locations/${location.id}/`);
			if (res.ok) visits = (await res.json()).visits;
		} catch {
			// Without the visits the usual warning still applies.
		}
	}
	const others = new Map<string, string>();
	for (const visit of visits ?? []) {
		for (const person of visit.travelers ?? []) {
			if (isOther(person.uuid)) others.set(person.uuid, travelerName(person));
		}
	}
	return { names: [...others.values()], othersUploads: 0 };
}

/** Delete the location; the error body, when it fails, is for ``apiErrorMessage``. */
export async function deleteLocation(
	id: string
): Promise<{ ok: true } | { ok: false; error: unknown }> {
	try {
		const res = await fetch(`/api/locations/${id}`, { method: 'DELETE' });
		if (res.ok) return { ok: true };
		return { ok: false, error: await res.json().catch(() => null) };
	} catch {
		return { ok: false, error: null };
	}
}

type Translate = (key: string, options?: { values?: Record<string, string | number> }) => string;

/** The confirm text: the usual warning, then who keeps a copy, then what of others' goes. */
export function deleteWarningText(
	t: Translate,
	warning: DeleteWarning | null,
	name: string
): string {
	return [
		t('adventures.location_delete_confirm', { values: { name } }),
		warning?.names.length
			? t('adventures.location_delete_travelers', { values: { names: warning.names.join(', ') } })
			: '',
		(warning?.othersUploads ?? 0) > 0
			? t('adventures.location_delete_uploads', { values: { count: warning?.othersUploads ?? 0 } })
			: ''
	]
		.filter(Boolean)
		.join(' ');
}
