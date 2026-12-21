import { describe, expect, it } from 'vitest';
import { prefersHour12 } from './dateFormat';

describe('prefersHour12 (OF-F9.1)', () => {
	it("follows the browser locale's own clock for the locale preference", () => {
		expect(prefersHour12('locale', 'de-DE')).toBe(false);
		expect(prefersHour12('locale', 'en-US')).toBe(true);
		expect(prefersHour12('locale', 'en-GB')).toBe(false);
	});

	it('keeps the clock of an explicit date format', () => {
		expect(prefersHour12('mdy', 'de-DE')).toBe(true);
		expect(prefersHour12('dmy', 'en-US')).toBe(false);
		expect(prefersHour12('ymd', 'en-US')).toBe(false);
	});
});
