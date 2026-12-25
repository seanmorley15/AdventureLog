import { afterEach, expect, it, vi } from 'vitest';
import { render } from 'vitest-browser-svelte';
import { Map as MapLibreMap } from 'maplibre-gl';
import { addMessages, init } from 'svelte-i18n';
import en from '../../../../locales/en.json';
import CollectionStory from './CollectionStory.svelte';

vi.mock('$app/env/public', () => ({ PUBLIC_CARTO_BASEMAP_API_KEY: '' }));
vi.mock('$app/state', () => ({ page: { data: {} } }));

addMessages('en', en);
init({ fallbackLocale: 'en', initialLocale: 'en' });

afterEach(() => vi.unstubAllGlobals());

it('draws a transport on the story map as a line from start to end', async () => {
	// An empty map style, so no tiles are fetched.
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => Response.json({ version: 8, sources: {}, layers: [] }))
	);
	const addSource = vi.spyOn(MapLibreMap.prototype, 'addSource');
	const addLayer = vi.spyOn(MapLibreMap.prototype, 'addLayer');

	render(CollectionStory as any, {
		dateFormat: 'iso',
		collection: {
			id: 'c1',
			name: 'Trip',
			type: 'trip',
			itinerary_days: [{ id: 'd1', index: 1, date: null }],
			itinerary: [
				{ id: 'i1', item: { type: 'transportation' }, object_id: 't1', day: 'd1', order: 0 }
			],
			transportations: [
				{
					id: 't1',
					name: 'Train',
					type: 'train',
					origin_latitude: 48.86,
					origin_longitude: 2.35,
					destination_latitude: 52.52,
					destination_longitude: 13.4
				}
			]
		}
	});

	await vi.waitFor(
		() =>
			expect(addLayer.mock.calls.map(([layer]) => layer)).toContainEqual(
				expect.objectContaining({ type: 'line', source: 'story-transports' })
			),
		{ timeout: 10000 }
	);
	const source = addSource.mock.calls.find(([id]) => id === 'story-transports')?.[1] as any;
	expect(source.data.features[0].geometry.coordinates).toEqual([
		[2.35, 48.86],
		[13.4, 52.52]
	]);
});
