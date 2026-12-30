interface Spot {
	id: string;
	latitude?: number | string | null;
	longitude?: number | string | null;
}

/** The address of the small map shown for something without a photo, or '' when it is not on the map. */
export function mapPictureUrl(
	kind: 'locations' | 'lodgings' | 'transportations',
	{ id, latitude, longitude }: Spot
): string {
	if (latitude == null || longitude == null) return '';
	// The server goes by the id. The spot is there so that a moved item is not shown its old map.
	return `/api/${kind}/${id}/map-picture?at=${latitude},${longitude}`;
}
