import { describe, expect, it } from 'vitest';
import { duplicateMatchActions } from './location-duplicates';

describe('duplicateMatchActions', () => {
	const trip = { id: 't1', name: 'Japan', locations: [{ id: 'a' }, { id: 'b' }] };

	it('offers nothing without a trip', () => {
		expect(duplicateMatchActions({ id: 'a' }, null)).toEqual({
			canAddToTrip: false,
			alreadyInTrip: false
		});
	});

	it('offers to add a location the trip does not hold', () => {
		expect(duplicateMatchActions({ id: 'c' }, trip)).toEqual({
			canAddToTrip: true,
			alreadyInTrip: false
		});
	});

	it('says so, and does not offer, when the trip already holds it', () => {
		expect(duplicateMatchActions({ id: 'b' }, trip)).toEqual({
			canAddToTrip: false,
			alreadyInTrip: true
		});
	});

	it('tolerates a trip with no loaded locations', () => {
		expect(duplicateMatchActions({ id: 'b' }, { id: 1, name: 'x' }).canAddToTrip).toBe(true);
	});
});
