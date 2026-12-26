import type { SearchEntityType } from './types.js';

/** The kinds of result the search page can narrow to: none overlap. */
export const searchFilters: { id: string; types?: SearchEntityType[] }[] = [
	{ id: 'all' },
	{ id: 'locations', types: ['location'] },
	{ id: 'collections', types: ['collection'] },
	{ id: 'lodging', types: ['lodging'] },
	{ id: 'transport', types: ['transportation'] },
	{ id: 'activities', types: ['activity'] },
	{ id: 'notes', types: ['note', 'checklist'] },
	{ id: 'world', types: ['country', 'region', 'city'] },
	{ id: 'people', types: ['user'] }
];

/** Undefined for everything. */
export function filterTypes(id: string): SearchEntityType[] | undefined {
	return searchFilters.find((filter) => filter.id === id)?.types;
}
