import { apiErrorMessage, type Schemas } from '#lib/api/index.js';

/** What taking a place away from the people who travelled there would do. See "Travelers" in API.md. */
export type UnlinkPreview = Schemas['UnlinkPreview'];
export type ReleasePreview = Omit<UnlinkPreview, 'removed_placements'>;
export type CollectionDeletePreview = Schemas['CollectionDeletePreview'];
export type DeletionPreview = Schemas['DeletionPreview'];
export type LocationDeletePreview = Schemas['LocationDeletePreview'];
export type PrivacyPreview = Schemas['PrivacyPreview'];
export type LeavePreview = Schemas['LeavePreview'];
/** `GET …/leave-preview/`: the removal preview plus the leaver's own uploads on shared visits. */
export type MemberLeavePreview = Schemas['MemberLeavePreview'];
export type AddTravelersPreview = Schemas['AddTravelersPreview'];
export type AddTravelersCandidate = Schemas['AddTravelersCandidate'];

/** Whether anyone gets a copy or anything is deleted: the cases that deserve a real dialog. */
export function hasTravelerImpact(
	preview: Pick<ReleasePreview, 'people_released' | 'visits_deleted' | 'others_uploads'>
): boolean {
	return (
		preview.people_released.length > 0 || preview.visits_deleted > 0 || preview.others_uploads > 0
	);
}

/** Thrown when a preview cannot be had; `message` is the server's, or empty when it gave none. */
export class PreviewError extends Error {}

async function readPreview<T>(res: Response): Promise<T> {
	const data = await res.json().catch(() => null);
	if (!res.ok || !data) throw new PreviewError(apiErrorMessage(data, ''));
	return data as T;
}

/** Who would get a copy if the place left the collection. Changes nothing. Throws on failure. */
export async function fetchUnlinkPreview(
	locationId: string,
	collectionId: string
): Promise<UnlinkPreview> {
	return readPreview(
		await fetch(`/api/locations/${locationId}/collections/${collectionId}/unlink-preview/`)
	);
}

/** Who would get their own copy if the place were deleted. Owner only. Throws on failure. */
export async function fetchLocationDeletePreview(
	locationId: string
): Promise<LocationDeletePreview> {
	return readPreview(await fetch(`/api/locations/${locationId}/delete-preview/`));
}

/** Who would get a copy of which places if the collection were deleted. Throws on failure. */
export async function fetchCollectionDeletePreview(
	collectionId: string
): Promise<CollectionDeletePreview> {
	return readPreview(await fetch(`/api/collections/${collectionId}/deletion-preview/`));
}
