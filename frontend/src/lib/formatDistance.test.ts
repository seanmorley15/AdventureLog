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
		expect(formatDistance(null, 0)).toBe('0.0 km');
	});
});
