const SORTS = ['updated_at', 'name', 'start_date', 'status'];

/** Reads the /collections URL into what the list API takes. Type and Status are separate filters. */
export function collectionListQuery(search: URLSearchParams) {
	const rawOrder = search.get('order_by');
	const rawStatus = search.get('status') || '';
	const rawType = search.get('type') || '';
	// Older links used status=folder. The list API filters that with type=folder.
	const type = rawStatus === 'folder' ? 'folder' : rawType;
	const status = rawStatus === 'folder' ? '' : rawStatus;
	// Trips with no chosen sort list what is happening first: in progress, upcoming, completed.
	const order_by =
		rawOrder && SORTS.includes(rawOrder) ? rawOrder : type === 'trip' ? 'status' : 'updated_at';
	const order_direction = search.get('order_direction') || 'desc';
	const page = search.get('page') || '1';

	// The page keeps order_by/order_direction in its own URL; the API takes one `ordering`.
	const ordering =
		order_by === 'status' ? 'status' : `${order_direction === 'desc' ? '-' : ''}${order_by}`;
	const params = new URLSearchParams({ ordering, page });
	if (status === 'upcoming' || status === 'in_progress' || status === 'completed') {
		params.set('status', status);
	}
	if (type === 'folder' || type === 'trip') {
		params.set('type', type);
	}
	// The plain list, which leads with the trips happening now or next.
	const plain = !type && !status && ordering === '-updated_at';
	return { order_by, order_direction, status, type, page, ordering, params, plain };
}
