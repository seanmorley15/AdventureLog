import { describe, expect, it } from 'vitest';
import { formatDistance } from './index';

describe('formatDistance', () => {
	it('shows miles with one decimal for imperial', () => {
		expect(formatDistance('imperial', 19800)).toBe('12.3 mi');
	});
	it('shows km with one decimal for metric', () => {
		expect(formatDistance('metric', 19800)).toBe('19.8 km');
	});
	it('defaults to metric when no preference is known', () => {
		expect(formatDistance(undefined, 1500)).toBe('1.5 km');
		expect(formatDistance(null, 0)).toBe('0 m');
	});
	it('shows whole metres below 1 km', () => {
		expect(formatDistance('metric', 350)).toBe('350 m');
		expect(formatDistance('metric', 999.4)).toBe('999 m');
		expect(formatDistance('metric', 1000)).toBe('1.0 km');
	});
	it('shows whole feet below 0.1 mi', () => {
		expect(formatDistance('imperial', 20)).toBe('66 ft');
		expect(formatDistance('imperial', 160)).toBe('525 ft');
		expect(formatDistance('imperial', 161)).toBe('0.1 mi');
	});
});
