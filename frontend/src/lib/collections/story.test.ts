import { describe, expect, it } from 'vitest';
import type { Collection, ContentImage, Transportation } from '#lib/types.js';
import { buildStory } from './story.js';

const leg = (id: string, over: Partial<Transportation> = {}) => ({
	id,
	name: id,
	type: 'train',
	origin_latitude: 48.86,
	origin_longitude: 2.35,
	destination_latitude: 52.52,
	destination_longitude: 13.4,
	...over
});

const trip = (...legs: ReturnType<typeof leg>[]) =>
	({
		itinerary_days: [{ id: 'd1', index: 1, date: null }],
		itinerary: legs.map((object, order) => ({
			id: `item-${object.id}`,
			item: { type: 'transportation' },
			object_id: object.id,
			day: 'd1',
			order
		})),
		transportations: legs
	}) as unknown as Collection;

const lines = (...legs: ReturnType<typeof leg>[]) =>
	buildStory(trip(...legs)).routes.map((route) => route.geometry.coordinates);

describe('story transport routes', () => {
	it('draws a straight line from start to end', () => {
		expect(lines(leg('train'))).toEqual([
			[
				[2.35, 48.86],
				[13.4, 52.52]
			]
		]);
	});

	it('draws a flight as an arc', () => {
		const [arc] = lines(leg('flight', { type: 'plane' }));
		expect(arc.length).toBeGreaterThan(2);
		expect(arc[0][0]).toBeCloseTo(2.35);
		expect(arc.at(-1)![0]).toBeCloseTo(13.4);
	});

	it('keeps a coordinate of zero', () => {
		expect(lines(leg('ferry', { origin_latitude: 0, origin_longitude: 0 }))[0][0]).toEqual([0, 0]);
	});

	// Coordinates are missing when the owner has not turned map pins on.
	it.each([
		'origin_latitude',
		'origin_longitude',
		'destination_latitude',
		'destination_longitude'
	] as const)('skips a leg without %s', (field) => {
		expect(lines(leg('hidden', { [field]: undefined }), leg('shown'))).toHaveLength(1);
	});

	it('skips a leg that ends where it starts', () => {
		const loop = leg('loop', { destination_latitude: 48.86, destination_longitude: 2.35 });
		expect(lines(loop, leg('shown'))).toHaveLength(1);
	});
});

it('includes transport photos in the story photos', () => {
	const image = { id: 'p1', image: '/media/images/p1.jpg' } as ContentImage;
	const story = buildStory(trip(leg('train', { images: [image] })));
	expect(story.photos.map((photo) => photo.id)).toEqual(['p1']);
});
