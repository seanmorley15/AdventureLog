import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { jobErrorMessage, runExport } from '#lib/jobs.js';
import { addToast } from '#lib/toasts.js';
import type { Collection, SlimCollection, User } from '#lib/types.js';

/**
 * What someone can do with a collection from its card and from its page, in menu order. `share` is
 * the people/link sheet, which also makes the share image; others get `share_image` on its own.
 */
export type CollectionAction =
	| 'edit'
	| 'share'
	| 'share_image'
	| 'copy_link'
	| 'download_pdf'
	| 'export_zip'
	| 'download_ics'
	| 'duplicate'
	| 'archive'
	| 'delete'
	| 'leave';

/**
 * Pass `user: null` for a reader who is not acting as themselves (the owner previewing the story).
 * A list item has no `audience`; on the trip page it says the reader can open it (a guest link, a
 * public story), which allows sharing and the PDF.
 */
export function collectionActions(
	c: Collection | SlimCollection,
	user: Pick<User, 'uuid'> | null
): CollectionAction[] {
	const me = user?.uuid ?? null;
	const isOwner = Boolean(me) && c.user === me;
	const isMember = !isOwner && Boolean(me) && (c.shared_with ?? []).includes(me!);
	const canOpen = isOwner || isMember || Boolean('audience' in c && c.audience);
	const visibility = c.visibility ?? (c.is_public ? 'public' : 'private');
	// The calendar file is the member's own calendar for the trip, so it needs dated days.
	const hasCalendar = (isOwner || isMember) && c.type === 'trip' && Boolean(c.start_date);

	const shown: [CollectionAction, boolean][] = [
		['edit', isOwner],
		['share', isOwner],
		['share_image', canOpen && !isOwner],
		['copy_link', isOwner && visibility === 'public'],
		['download_pdf', canOpen],
		['export_zip', isOwner],
		['download_ics', hasCalendar],
		['duplicate', isOwner],
		['archive', isOwner],
		['delete', isOwner],
		['leave', isMember]
	];
	return shown.filter(([, ok]) => ok).map(([action]) => action);
}

/** Copy a collection you own; the new one, or null when that failed. */
export async function duplicateCollection(id: string): Promise<Collection | null> {
	try {
		const res = await fetch(`/api/collections/${id}/duplicate/`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' }
		});
		return res.ok ? ((await res.json()) as Collection) : null;
	} catch {
		return null;
	}
}

/** Save the trip as an .ics file (your own calendar for it). Throws when it can't be made. */
export async function downloadTripCalendar(id: string): Promise<void> {
	const response = await fetch(`/api/calendar/ics/?collection=${encodeURIComponent(id)}`);
	if (!response.ok) throw new Error('Unable to generate calendar');
	const match = /filename="?([^";]+)"?/.exec(response.headers.get('Content-Disposition') || '');
	const url = URL.createObjectURL(await response.blob());
	const link = document.createElement('a');
	link.href = url;
	link.download = match?.[1] || 'trip.ics';
	link.click();
	URL.revokeObjectURL(url);
}

/** Export the collection as a ZIP: it is built on the server in the background, then saved. Reports with toasts. */
export async function exportCollectionZip(id: string): Promise<void> {
	const $t = get(t);
	addToast('info', $t('jobs.preparing'));
	try {
		await runExport(`/api/collections/${id}/archive/`);
		addToast('success', $t('adventures.export_success'));
	} catch (e) {
		addToast('error', jobErrorMessage(e, $t('adventures.export_failed')));
	}
}
