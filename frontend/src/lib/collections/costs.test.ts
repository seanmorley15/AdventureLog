import { describe, expect, it } from 'vitest';
import type { Collection, Location, Visit } from '#lib/types.js';
import { buildCostEntries, summarizeCostEntries, tripCostLines } from './costs';

const trip = { id: 'trip', start_date: '2026-06-01', end_date: '2026-06-03' };

function visit(id: string, cost: string | null, currency: string | null, collection = 'trip') {
	return {
		id,
		start_date: '2026-06-02T00:00:00Z',
		end_date: '2026-06-02T00:00:00Z',
		collection,
		cost,
		cost_currency: currency
	} as unknown as Visit;
}

function stop(
	id: string,
	price: string | null,
	priceCurrency: string | null,
	visits: Visit[] = [],
	visitIds: string[] = visits.map((v) => v.id)
) {
	return {
		id,
		price,
		price_currency: priceCurrency,
		visits,
		trip_visit: { you: visitIds.length > 0, others: [], dates: [], visit_ids: visitIds }
	} as unknown as Location;
}

function collectionOf(locations: Location[]) {
	return { ...trip, locations, transportations: [], lodging: [] } as unknown as Collection;
}

describe('tripCostLines', () => {
	it('uses a visited stop’s visit cost over its price', () => {
		const lines = tripCostLines(
			collectionOf([stop('a', '20.00', 'EUR', [visit('v1', '12.00', 'EUR')])])
		);
		expect(lines).toEqual([{ locationId: 'a', amount: 12, currency: 'EUR', kind: 'actual' }]);
	});

	it('uses an unvisited stop’s price as expected', () => {
		const lines = tripCostLines(collectionOf([stop('a', '20.00', 'EUR')]));
		expect(lines).toEqual([{ locationId: 'a', amount: 20, currency: 'EUR', kind: 'expected' }]);
	});

	it('sums this trip’s visit costs per currency, ignoring other visits', () => {
		const lines = tripCostLines(
			collectionOf([
				stop(
					'a',
					'20.00',
					'EUR',
					[
						visit('v1', '12.00', 'EUR'),
						visit('v2', '3.50', 'EUR'),
						visit('v3', '1000', 'JPY'),
						visit('other', '99.00', 'EUR', 'another-trip')
					],
					['v1', 'v2', 'v3']
				)
			])
		);
		expect(lines).toEqual([
			{ locationId: 'a', amount: 15.5, currency: 'EUR', kind: 'actual' },
			{ locationId: 'a', amount: 1000, currency: 'JPY', kind: 'actual' }
		]);
	});

	it('falls back to the price when the trip’s visits have no cost', () => {
		const lines = tripCostLines(
			collectionOf([stop('a', '20.00', 'EUR', [visit('v1', null, null)])])
		);
		expect(lines).toEqual([{ locationId: 'a', amount: 20, currency: 'EUR', kind: 'expected' }]);
	});
});

describe('Trip Costs totals', () => {
	it('keeps a total per currency, with no conversion', () => {
		const collection = collectionOf([
			stop('a', '20.00', 'EUR', [visit('v1', '12.00', 'EUR')]),
			stop('b', '30.00', 'USD')
		]);
		const labels = { lodging: 'Lodging', transportation: 'Transport', location: 'Locations' };
		const totals = summarizeCostEntries(buildCostEntries(collection, 'USD'), 'en-US', labels);
		expect(totals.map((group) => [group.currency, group.total])).toEqual([
			['EUR', 12],
			['USD', 30]
		]);
		expect(totals.map((group) => group.categories.map((c) => c.kind))).toEqual([
			['actual'],
			['expected']
		]);
	});
});
