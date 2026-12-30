import { describe, expect, it } from 'vitest';
import { buildStory } from './story.js';
import type { Collection, ContentImage, Transportation } from '#lib/types.js';

function makeImage(id: string, url: string, immich_id: string | null = null): ContentImage {
	return {
		id,
		image: url,
		is_primary: false,
		immich_id,
		source: (immich_id ? 'immich' : 'local') as ContentImage['source']
	};
}

describe('buildStory transportation images', () => {
	it('includes local and Immich transportation images in story photos and entry object', () => {
		const localImg = makeImage('img-1', 'https://example.com/media/plane.jpg', null);
		const immichImg = makeImage('img-2', 'https://example.com/immich/asset-123', 'asset-123');
		const transport: Transportation = {
			id: 't-1',
			user: 'u-1',
			type: 'plane',
			name: 'Flight to Lisbon',
			description: null,
			rating: null,
			price: null,
			price_currency: null,
			link: null,
			date: '2026-05-01T10:00:00Z',
			end_date: '2026-05-01T13:00:00Z',
			start_timezone: 'UTC',
			end_timezone: 'UTC',
			flight_number: 'TP101',
			from_location: 'Madrid',
			to_location: 'Lisbon',
			origin_latitude: 40.47,
			origin_longitude: -3.56,
			destination_latitude: 38.77,
			destination_longitude: -9.13,
			start_code: 'MAD',
			end_code: 'LIS',
			is_public: true,
			distance: 500,
			collection: 'c-1',
			created_at: '2026-05-01T00:00:00Z',
			updated_at: '2026-05-01T00:00:00Z',
			images: [localImg, immichImg],
			attachments: []
		};

		const collection = {
			id: 'c-1',
			user: 'u-1',
			name: 'Portugal Trip',
			description: '',
			is_public: true,
			shared_with: undefined,
			itinerary_days: [
				{
					id: 'd-1',
					collection: 'c-1',
					date: '2026-05-01',
					name: 'Day 1',
					description: null,
					index: 1
				}
			],
			itinerary: [
				{
					id: 'item-1',
					collection: 'c-1',
					day: 'd-1',
					day_index: 1,
					order: 0,
					object_id: 't-1',
					content_type: 'transportation',
					is_global: false,
					is_optional: false,
					start_time: null,
					end_time: null
				}
			],
			transportations: [transport],
			locations: [],
			lodging: [],
			notes: [],
			checklists: [],
			status: null,
			days_until_start: null
		} as unknown as Collection;

		const story = buildStory(collection);
		expect(story.chapters).toHaveLength(1);
		expect(story.chapters[0].entries).toHaveLength(1);
		expect(story.chapters[0].entries[0].kind).toBe('transportation');
		expect(story.photos.map((p) => p.image)).toEqual([
			'https://example.com/media/plane.jpg',
			'https://example.com/immich/asset-123'
		]);
	});
});
