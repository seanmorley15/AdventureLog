import type { ContentImage, ImageSource, Visit } from '#lib/types.js';
import { DateTime } from 'luxon';

export function normalizeContentImage(
	partial: Partial<ContentImage> & Pick<ContentImage, 'id' | 'image'>
): ContentImage {
	return {
		id: partial.id,
		image: partial.image,
		is_primary: partial.is_primary ?? false,
		immich_id: partial.immich_id ?? null,
		source: partial.source ?? 'upload',
		source_url: partial.source_url ?? null,
		latitude: partial.latitude ?? null,
		longitude: partial.longitude ?? null
	};
}

export function googleContentImage(id: string, image: string, isPrimary = false): ContentImage {
	return normalizeContentImage({ id, image, is_primary: isPrimary, source: 'google' });
}

export function defaultImageSource(source?: ImageSource | null): ImageSource {
	return source ?? 'upload';
}

/**
 * Add a photo file to a record (`POST /api/images/`), e.g. a visit. Throws when it fails; callers
 * show their own message.
 */
export async function uploadContentImage(
	file: File,
	contentType: string,
	objectId: string
): Promise<ContentImage> {
	const body = new FormData();
	body.append('image', file);
	body.append('content_type', contentType);
	body.append('object_id', objectId);
	const response = await fetch('/api/images/', { method: 'POST', body });
	if (!response.ok) throw new Error(`Image upload failed (${response.status})`);
	return normalizeContentImage(await response.json());
}

/** Upload photo files to a visit one by one: the photos added, and how many failed. */
export async function uploadVisitPhotos(
	visitId: string,
	files: File[]
): Promise<{ added: ContentImage[]; failed: number }> {
	const added: ContentImage[] = [];
	let failed = 0;
	for (const file of files) {
		try {
			added.push(await uploadContentImage(file, 'visit', visitId));
		} catch (error) {
			console.error('Visit photo upload failed:', error);
			failed += 1;
		}
	}
	return { added, failed };
}

/**
 * The day (`YYYY-MM-DD`) a visit started, in its own zone; an all-day visit has none and reads
 * as its UTC date. Null without a start.
 */
export function visitLocalDay(start?: string | null, timezone?: string | null): string | null {
	if (!start) return null;
	return DateTime.fromISO(start, { zone: timezone || 'UTC' }).toISODate();
}

/**
 * A location's gallery with ``visit``'s photos replaced by ``photos``, each naming the visit: what
 * the server sends after the visit's photos change.
 */
export function withVisitPhotos(
	gallery: ContentImage[],
	visit: Pick<Visit, 'id' | 'start_date' | 'timezone'>,
	photos: ContentImage[]
): ContentImage[] {
	const ref = { id: visit.id, start_date: visit.start_date, timezone: visit.timezone };
	return [
		...gallery.filter((image) => image.visit?.id !== visit.id),
		...photos.map((image) => ({ ...image, visit: ref }))
	];
}

/** The day a gallery photo's visit started (`visitLocalDay`). Null for the location's own photos. */
export function visitPhotoDay(image: ContentImage): string | null {
	return visitLocalDay(image.visit?.start_date, image.visit?.timezone);
}
