import { apiErrorMessage } from '#lib/api/index.js';
import { djangoSessionFetch, requireUser } from '#lib/index.server.js';
import { filterTypes, searchFilters } from '#lib/search/filters.js';
import type { SearchHit, SearchResponse } from '#lib/search/types.js';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
	requireUser(event);

	const asked = event.url.searchParams;
	// `query` is the name older links use.
	const query = (asked.get('q') || asked.get('query') || '').trim();
	const wanted = asked.get('filter');
	const filter = searchFilters.find(({ id }) => id === wanted)?.id ?? 'all';
	const page = {
		query,
		filter,
		results: [] as SearchHit[],
		total: 0,
		error: null as string | null
	};
	if (!query) return page;

	const params = new URLSearchParams({ q: query, limit: '20' });
	const types = filterTypes(filter);
	if (types) params.set('types', types.join(','));

	const res = await djangoSessionFetch(event, `/api/search/?${params}`);
	const answer = await res.json().catch(() => null);
	if (!res.ok)
		return { ...page, error: apiErrorMessage(answer, 'Search did not work. Try again.') };
	const { results, count } = answer as SearchResponse;
	return { ...page, results, total: count };
};
