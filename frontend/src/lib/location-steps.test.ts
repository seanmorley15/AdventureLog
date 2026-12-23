import { describe, expect, it } from 'vitest';
import { locationStepStates } from './location-steps.js';

describe('locationStepStates', () => {
	it('marks the selected step current and a fresh modal upcoming', () => {
		expect(locationStepStates(0, { saved: false, imageCount: 0, visitCount: 0 })).toEqual([
			'current',
			'upcoming',
			'upcoming',
			'upcoming'
		]);
	});
	it('marks quick start done once past it, details done once saved', () => {
		expect(locationStepStates(1, { saved: false, imageCount: 0, visitCount: 0 })).toEqual([
			'done',
			'current',
			'upcoming',
			'upcoming'
		]);
		expect(locationStepStates(2, { saved: true, imageCount: 0, visitCount: 1 })).toEqual([
			'done',
			'done',
			'current',
			'done'
		]);
	});
	it('marks media done only when there are images', () => {
		expect(locationStepStates(3, { saved: true, imageCount: 2, visitCount: 0 })).toEqual([
			'done',
			'done',
			'done',
			'current'
		]);
	});
});
