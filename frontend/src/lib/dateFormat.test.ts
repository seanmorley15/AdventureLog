import { describe, expect, it } from 'vitest';
import { formatLocalDate, prefersHour12 } from './dateFormat';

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

describe('formatLocalDate', () => {
	it('shows the viewer-local day of a UTC instant, not its UTC date', () => {
		const iso = new Date(2026, 11, 22, 21, 30).toISOString(); // 21:30 local on Dec 22
		expect(formatLocalDate(iso, 'ymd')).toBe('2026-12-22');
	});

	it('is empty for nothing or garbage', () => {
		expect(formatLocalDate(null)).toBe('');
		expect(formatLocalDate('nope')).toBe('');
	});
});
