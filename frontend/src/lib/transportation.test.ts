import { describe, expect, it } from 'vitest';
import {
	emptyEnd,
	endQuery,
	numberLabel,
	pickedEnd,
	pinOf,
	routeName,
	savedEnd
} from './transportation';

const place = (name: string, location = '') => ({
	id: name,
	name,
	location,
	lat: 40.6,
	lng: -73.8
});

describe('ends of a journey', () => {
	it('lets go of the pin when another name is typed, and takes it back with the name', () => {
		const end = pickedEnd('train', 'penn', place('Penn Station'));
		expect(pinOf(end)).toMatchObject({ lat: 40.6, lng: -73.8 });
		expect(pinOf({ ...end, name: 'Boston' })).toBeNull();
		expect(pinOf({ ...end, name: 'Penn Station' })).not.toBeNull();
	});

	it('keeps the saved pin, also on the equator and without a name', () => {
		expect(pinOf(savedEnd(null, null, 0, 0))).toMatchObject({ lat: 0, lng: 0 });
		expect(pinOf(savedEnd('Home', null, null, null))).toBeNull();
	});

	it('takes an airport code from what was typed or found, never from a city name', () => {
		expect(pickedEnd('plane', 'jfk', place('John F. Kennedy')).code).toBe('JFK');
		expect(pickedEnd('plane', 'hartford', place('Bradley (BDL)')).code).toBe('BDL');
		expect(pickedEnd('plane', 'rome', place('Fiumicino Airport')).code).toBe('');
		expect(pickedEnd('bus', 'jfk', place('JFK stop')).code).toBe('');
	});

	it('searches airports for flights only', () => {
		expect(endQuery('plane', 'Hartford')).toBe('Hartford Airport');
		expect(endQuery('plane', 'Heathrow airport')).toBe('Heathrow airport');
		expect(endQuery('train', 'Hartford')).toBe('Hartford');
	});
});

describe('name of a journey', () => {
	const from = { ...emptyEnd(), name: 'Kennedy', code: 'JFK' };
	const to = { ...emptyEnd(), name: 'Heathrow', code: 'LHR' };

	it('is the codes for a flight and the places otherwise', () => {
		expect(routeName({ type: 'plane', from, to })).toBe('JFK → LHR');
		expect(routeName({ type: 'car', from, to })).toBe('Kennedy → Heathrow');
		expect(routeName({ type: 'plane', from: { ...from, code: '' }, to })).toBe(
			'Kennedy → Heathrow'
		);
	});

	it('is empty without both ends', () => {
		expect(routeName({ type: 'car', from, to: emptyEnd() })).toBe('');
	});
});

describe('number of a journey', () => {
	it('fits the type, and an entered one is never hidden', () => {
		expect(numberLabel('plane')).toBe('transportation.flight_number');
		expect(numberLabel('car')).toBe('lodging.reservation_number');
		expect(numberLabel('walking')).toBeNull();
		expect(numberLabel('walking', 'A1')).toBe('lodging.reservation_number');
	});
});
