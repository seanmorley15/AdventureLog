import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
import type { Collection, CollectionInvite } from '#lib/types.js';
import { buildCollectionShareMeta } from '#lib/shareMeta.server.js';
import { MAX_LOCATIONS_AT_ONCE } from '#lib/collections/load.js';
const endpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

export const load = (async (event) => {
	// The event's own fetch tells Django the visitor's time zone (`handleFetch`).
	const { fetch } = event;
	const id = event.params as { id: string };

	// A guest link: keep its token in a cookie so later API and media requests carry it,
	// then drop it from the address bar.
	const guestParam = event.url.searchParams.get('guest');
	if (guestParam) {
		event.cookies.set(GUEST_COOKIE, guestParam, {
			path: '/',
			httpOnly: true,
			sameSite: 'lax',
			secure: event.url.protocol === 'https:',
			maxAge: 60 * 60 * 24 * 30
		});
		const clean = new URL(event.url);
		clean.searchParams.delete('guest');
		redirect(303, `${clean.pathname}${clean.search}`);
	}

	let sessionid = event.cookies.get('sessionid');
	const guestToken = event.cookies.get(GUEST_COOKIE);
	const query = new URLSearchParams();
	const secret = event.url.searchParams.get('s');
	if (secret) query.set('s', secret);
	// The owner's preview of what people with the link see.
	if (event.url.searchParams.get('preview') === 'story') query.set('as', 'story');
	const read = (path: string, params: Record<string, string>) =>
		fetch(
			`${endpoint}/api/collections/${id.id}/${path}?${new URLSearchParams([...query, ...Object.entries(params)])}`,
			{
				headers: {
					Cookie: `sessionid=${sessionid}`,
					...(guestToken ? { 'X-Guest-Token': guestToken } : {})
				}
			}
		);
	const request = await read('', { locations: 'false' });
	const collection = request.ok ? ((await request.json()) as Collection) : null;
	// A long list of locations is read by the page itself, a part at a time (`locationsLeftOut`).
	const count = collection?.location_count ?? 0;
	if (collection && count > 0 && count <= MAX_LOCATIONS_AT_ONCE) {
		const locations = await read('locations/', { page_size: String(MAX_LOCATIONS_AT_ONCE) });
		if (locations.ok) collection.locations = (await locations.json()).results;
	}

	// Asked to join: the answer is given here, also when a public story or a guest link opens it.
	const outside =
		!collection || collection.audience?.role === 'public' || !!collection.audience?.is_guest;
	const invites =
		outside && event.locals.pendingInviteCount
			? await djangoSessionJson<CollectionInvite[]>(event, '/api/collections/invitations/')
			: null;
	const invite = invites?.find((one) => one.collection === id.id) ?? null;

	if (!collection) {
		console.error('Failed to fetch adventure ' + id.id);
		return {
			props: {
				adventure: null
			},
			invite,
			// Said for any token that opens nothing, so it does not tell whether the collection exists.
			guestLinkFailed: !!guestToken,
			shareMeta: null
		};
	} else {
		return {
			props: {
				adventure: collection
			},
			invite,
			guestLinkFailed: false,
			shareMeta: buildCollectionShareMeta(collection, event.url.origin)
		};
	}
}) satisfies PageServerLoad;

import type { Actions } from '@sveltejs/kit';
import { backendApiUrl, djangoSessionJson, fetchCSRFToken } from '#lib/index.server.js';
import { GUEST_COOKIE } from '#lib/server/django-proxy.js';

export const actions: Actions = {
	delete: async (event) => {
		const id = event.params as { id: string };
		const adventureId = id.id;

		if (!adventureId) {
			return {
				status: 400,
				error: new Error('Bad request')
			};
		}

		let sessionId = event.cookies.get('sessionid');

		if (!sessionId) {
			return {
				status: 401,
				error: new Error('Unauthorized')
			};
		}

		let csrfToken = await fetchCSRFToken();

		let res = await fetch(backendApiUrl(`/api/collections/${event.params.id}`), {
			method: 'DELETE',
			headers: {
				Cookie: `sessionid=${sessionId}; csrftoken=${csrfToken}`,
				'Content-Type': 'application/json',
				'X-CSRFToken': csrfToken,
				Referer: event.url.origin // Include Referer header
			},
			credentials: 'include'
		});

		if (!res.ok) {
			return {
				status: res.status,
				error: new Error('Failed to delete collection')
			};
		} else {
			return {
				status: 204
			};
		}
	}
};
