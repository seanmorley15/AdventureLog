import type { ContentImage, ImageSource, PhotoCredit } from '#lib/types.js';
import { visitLocalDates } from '#lib/visit-dates.js';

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
		credit: partial.credit ?? null,
		latitude: partial.latitude ?? null,
		longitude: partial.longitude ?? null
	};
}

/** A photo found with a place, not saved yet. Google's come through this server; its address tells. */
export function placeContentImage(
	id: string,
	image: string,
	isPrimary = false,
	credits: Record<string, PhotoCredit> = {}
): ContentImage {
	const google = image.startsWith('/api/places/photo/');
	const wikimedia = /^https:\/\/\w+\.wikimedia\.org\//.test(image);
	return normalizeContentImage({
		id,
		image,
		is_primary: isPrimary,
		source: google ? 'google' : wikimedia ? 'wikipedia' : 'url',
		source_url: google ? null : image,
		credit: credits[image]
	});
}

export function defaultImageSource(source?: ImageSource | null): ImageSource {
	return source ?? 'upload';
}

/** The day a gallery photo's visit started (`visitLocalDates`). Null for the location's own photos. */
export function visitPhotoDay(image: ContentImage): string | null {
	return image.visit ? visitLocalDates(image.visit).start : null;
}
