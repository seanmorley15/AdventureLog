import { describe, expect, it } from 'vitest';
import { inTrip, ownerFitsTrip } from './location-duplicates';

describe('inTrip', () => {
	const trip = { id: 't1', name: 'Japan', locations: [{ id: 'a' }, { id: 'b' }] };

	it('is false for a location the trip does not hold', () => {
		expect(inTrip({ id: 'c' }, trip)).toBe(false);
	});

	it('is true when the trip already holds it', () => {
		expect(inTrip({ id: 'b' }, trip)).toBe(true);
	});

	it('tolerates a trip with no loaded locations', () => {
		expect(inTrip({ id: 'b' }, { id: 1, name: 'x' })).toBe(false);
	});
});

describe('ownerFitsTrip', () => {
	const trip = { id: 't1', name: 'Japan', user: 'owner', shared_with: ['member'] };

	it('fits your own match, the trip owner and a member', () => {
		expect(ownerFitsTrip({ owner: 'me' }, trip, 'me')).toBe(true);
		expect(ownerFitsTrip({ owner: 'owner' }, trip, 'me')).toBe(true);
		expect(ownerFitsTrip({ owner: 'member' }, trip, 'me')).toBe(true);
	});

	it('does not fit a match owned by someone outside the trip', () => {
		expect(ownerFitsTrip({ owner: 'friend' }, trip, 'me')).toBe(false);
		expect(ownerFitsTrip({ owner: 'friend' }, { id: 1, name: 'x' }, null)).toBe(false);
	});
});
