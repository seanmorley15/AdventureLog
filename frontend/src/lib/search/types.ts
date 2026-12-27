export type SearchEntityType =
	| 'location'
	| 'collection'
	| 'lodging'
	| 'transportation'
	| 'note'
	| 'checklist'
	| 'activity'
	| 'country'
	| 'region'
	| 'city'
	| 'user';

export type SearchHit = {
	type: SearchEntityType;
	id: string;
	title: string;
	subtitle: string;
	url: string;
	score: number;
	meta?: Record<string, unknown>;
};

export type SearchResponse = {
	query: string;
	count: number;
	limit: number;
	offset: number;
	results: SearchHit[];
	facets: Partial<Record<SearchEntityType, number>>;
};

/** Your own things, or places in the world. */
export type SearchTab = 'log' | 'places';
