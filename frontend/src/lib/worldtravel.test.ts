import { describe, expect, it } from 'vitest';
import type { Country } from '#lib/types.js';
import { countryStatus, groupBySubregion, toPoints } from './worldtravel.js';

const country = (name: string, subregion: string | null) => ({ name, subregion }) as Country;

describe('countryStatus', () => {
	it('does not call a country without regions complete', () => {
		expect(countryStatus({ num_visits: 0, num_regions: 0 })).toBe('none');
		expect(countryStatus({ num_visits: 2, num_regions: 47 })).toBe('partial');
		expect(countryStatus({ num_visits: 47, num_regions: 47 })).toBe('complete');
	});
});

describe('groupBySubregion', () => {
	it('sorts groups and their countries, with those without a group last', () => {
		const groups = groupBySubregion(
			[
				country('Antarctica', null),
				country('Spain', 'Southern Europe'),
				country('Japan', 'Eastern Asia'),
				country('Italy', 'Southern Europe')
			],
			'Elsewhere'
		);
		expect(groups.map((g) => [g.name, g.countries.map((c) => c.name)])).toEqual([
			['Eastern Asia', ['Japan']],
			['Southern Europe', ['Italy', 'Spain']],
			['Elsewhere', ['Antarctica']]
		]);
	});
});

describe('toPoints', () => {
	it('leaves out items without a position', () => {
		const points = toPoints(
			[
				{ id: 1, latitude: '35.5', longitude: 139 },
				{ id: 2, latitude: null, longitude: null },
				{ id: 3, latitude: 0, longitude: 0 }
			],
			({ id }) => ({ id })
		);
		expect(points.features).toEqual([
			{
				type: 'Feature',
				geometry: { type: 'Point', coordinates: [139, 35.5] },
				properties: { id: 1 }
			}
		]);
	});
});
