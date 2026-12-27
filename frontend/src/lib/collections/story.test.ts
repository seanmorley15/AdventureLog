import { describe, expect, it } from 'vitest';
import type { Collection, ContentImage, Transportation } from '#lib/types.js';
import { buildStory, storyPinLabel, type StoryPin } from './story.js';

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

describe('story attached tracks', () => {
	const track = {
		type: 'Feature',
		properties: {},
		geometry: {
			type: 'LineString',
			coordinates: [
				[2, 48],
				[3, 49]
			]
		}
	};

	it('draws an attached track instead of the straight line', () => {
		const story = buildStory(
			trip(leg('drive', { attachments: [{ id: 'a', geojson: track }] as any }))
		);
		expect(story.routes).toEqual([]);
		expect(story.attachedTracks).toEqual([track]);
	});

	it('keeps the straight line when the attachment holds no line', () => {
		const attachments = [
			{ id: 'pdf', geojson: null },
			{ id: 'empty', geojson: { type: 'FeatureCollection', features: [] } }
		] as any;
		const story = buildStory(trip(leg('drive', { attachments })));
		expect(story.routes).toHaveLength(1);
		expect(story.attachedTracks).toEqual([]);
	});

	it('keeps the straight line when the attachment holds only single points', () => {
		const single = [[2, 48]];
		const geometries = [
			{ type: 'LineString', coordinates: single },
			{ type: 'MultiLineString', coordinates: [single, single] }
		];
		const features = geometries.map((geometry) => ({ ...track, geometry }));
		const attachments = [{ id: 'a', geojson: { type: 'FeatureCollection', features } }] as any;
		const story = buildStory(trip(leg('drive', { attachments })));
		expect(story.routes).toHaveLength(1);
		expect(story.attachedTracks).toEqual([]);
	});

	it('draws a track with one part of two points', () => {
		const geometry = {
			type: 'MultiLineString',
			coordinates: [[[2, 48]], track.geometry.coordinates]
		};
		const attachments = [{ id: 'a', geojson: { ...track, geometry } }] as any;
		expect(buildStory(trip(leg('drive', { attachments }))).attachedTracks).toHaveLength(1);
	});

	it('draws the track of a stay once, however many days it covers', () => {
		const story = buildStory({
			itinerary_days: [1, 2, 3].map((index) => ({ id: `d${index}`, index, date: null })),
			itinerary: [
				{
					id: 'item-hut',
					item: { type: 'lodging' },
					object_id: 'hut',
					day: 'd1',
					day_index: 1,
					span_end_index: 3,
					order: 0
				}
			],
			lodging: [
				{
					id: 'hut',
					name: 'Hut',
					attachments: [{ id: 'a', geojson: { type: 'FeatureCollection', features: [track] } }]
				}
			]
		} as unknown as Collection);
		expect(story.chapters.flatMap((chapter) => chapter.entries)).toHaveLength(3);
		expect(story.attachedTracks).toEqual([track]);
	});
});

it('numbers pins by day for the whole trip and by stop within a day', () => {
	const pin = { chapter: 'day-2', label: '1', day: 2, kind: 'location' } as StoryPin;
	expect(storyPinLabel(pin, null)).toBe('2');
	expect(storyPinLabel(pin, 'day-1')).toBe('2');
	expect(storyPinLabel(pin, 'day-2')).toBe('1');
	expect(storyPinLabel({ ...pin, day: null }, null)).toBe('1');
	expect(storyPinLabel({ ...pin, kind: 'lodging', label: '🛏' }, null)).toBe('🛏');
});
