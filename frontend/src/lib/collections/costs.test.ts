import { describe, expect, it } from 'vitest';
import type { Collection } from '#lib/types.js';
import { buildCostEntries, summarizeCostEntries } from './costs.js';

const labels = { lodging: 'Lodging', transportation: 'Transport', location: 'Places' };

function trip(parts: Partial<Collection>): Collection {
	return { locations: [], transportations: [], lodging: [], ...parts } as unknown as Collection;
}

describe('trip costs by booking status', () => {
	it('splits each currency by status, settled first and untracked last', () => {
		const collection = trip({
			lodging: [
				{ price: 500, price_currency: 'AUD', booking_status: 'paid' },
				{ price: 300, price_currency: 'AUD', booking_status: 'deposit_paid' }
			] as any,
			transportations: [
				{ price: 200, price_currency: 'AUD', booking_status: 'reserved' },
				{ price: 50, price_currency: 'AUD', booking_status: null }
			] as any,
			locations: [{ price: 40, price_currency: 'AUD', booking_status: 'not_booked' }] as any
		});
		const [aud] = summarizeCostEntries(buildCostEntries(collection, 'AUD'), 'en-AU', labels);
		expect(aud.total).toBe(1090);
		expect(aud.statuses.map((row) => [row.status, row.total, row.count])).toEqual([
			['paid', 500, 1],
			['deposit_paid', 300, 1],
			['reserved', 200, 1],
			['not_booked', 40, 1],
			['unset', 50, 1]
		]);
	});

	it('keeps statuses apart per currency and treats unknown values as untracked', () => {
		const collection = trip({
			lodging: [
				{ price: 100, price_currency: 'JPY', booking_status: 'paid' },
				{ price: 10, price_currency: 'AUD', booking_status: 'bogus' }
			] as any
		});
		const summary = summarizeCostEntries(buildCostEntries(collection, 'AUD'), 'en-AU', labels);
		expect(
			summary.map((group) => [group.currency, group.statuses.map((row) => row.status)])
		).toEqual([
			['AUD', ['unset']],
			['JPY', ['paid']]
		]);
	});

	it('skips items without a price', () => {
		const collection = trip({ lodging: [{ price: null, booking_status: 'paid' }] as any });
		expect(summarizeCostEntries(buildCostEntries(collection, 'AUD'), 'en-AU', labels)).toEqual([]);
	});
});
