import type { PageServerLoad } from './$types';
import { failLoad, requireUser } from '#lib/index.server.js';
import type { User } from '#lib/types.js';
const PUBLIC_SERVER_URL = process.env['PUBLIC_SERVER_URL'];
const serverEndpoint = PUBLIC_SERVER_URL || 'http://localhost:8000';

const PAGE_SIZE = 24;

export const load = (async (event) => {
	requireUser(event);
	const sessionId = event.cookies.get('sessionid');

	const asked = event.url.searchParams;
	const q = asked.get('q')?.trim() ?? '';
	const staff = asked.get('show') === 'staff';
	const sort: 'name' | 'recent' = asked.get('sort') === 'recent' ? 'recent' : 'name';
	const page = Math.max(1, Number.parseInt(asked.get('page') ?? '', 10) || 1);

	const query = new URLSearchParams({
		page: String(page),
		page_size: String(PAGE_SIZE),
		ordering: sort === 'recent' ? '-date_joined' : 'name'
	});
	if (q) query.set('q', q);
	if (staff) query.set('is_staff', 'true');

	const res = await fetch(`${serverEndpoint}/api/users/?${query}`, {
		headers: {
			Cookie: `sessionid=${sessionId}`
		}
	});
	if (!res.ok) {
		failLoad(event, res.status, 'Failed to load users');
	}
	const data = await res.json();
	const count = data.count as number;
	return {
		props: {
			users: data.results as User[],
			count,
			page,
			totalPages: Math.max(1, Math.ceil(count / PAGE_SIZE)),
			q,
			staff,
			sort
		}
	};
}) satisfies PageServerLoad;
