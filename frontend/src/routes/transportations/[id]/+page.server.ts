import type { PageServerLoad } from './$types';
import type { Transportation } from '#lib/types.js';
import { djangoSessionJson } from '#lib/server/django-auth.js';
import { GUEST_COOKIE } from '#lib/server/django-proxy.js';

export const load = (async (event) => {
	// Someone reading a collection through a guest link opens what is in it, as on the location page.
	const guestToken = event.cookies.get(GUEST_COOKIE);
	const transportation = await djangoSessionJson<Transportation>(
		event,
		`/api/transportations/${event.params.id}/`,
		{
			headers: guestToken ? { 'X-Guest-Token': guestToken } : {}
		}
	);
	return { props: { transportation } };
}) satisfies PageServerLoad;
