import { describe, expect, it } from 'vitest';
import { formatLocalDate, parseTypedTime, prefersHour12 } from './dateFormat';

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

describe('parseTypedTime', () => {
	it.each([
		['14:30', '14:30'],
		['9:05', '09:05'],
		['9.05', '09:05'],
		['930', '09:30'],
		['1430', '14:30'],
		['14', '14:00'],
		['2:30 pm', '14:30'],
		['2:30\u202fPM', '14:30'],
		['2pm', '14:00'],
		['2 p.m.', '14:00'],
		['12am', '00:00'],
		['12 pm', '12:00'],
		['0:00', '00:00']
	])('reads %s as %s', (typed, time) => {
		expect(parseTypedTime(typed)).toBe(time);
	});

	it.each(['', 'noonish', '24:00', '12:60', '13 pm', '0 am', '12:3', '12345'])(
		'refuses %j',
		(typed) => {
			expect(parseTypedTime(typed)).toBeNull();
		}
	);

	it('stays in the afternoon when am or pm is left out there', () => {
		expect(parseTypedTime('4:30', true)).toBe('16:30');
		expect(parseTypedTime('4:30 am', true)).toBe('04:30');
		expect(parseTypedTime('12:30', true)).toBe('12:30');
		expect(parseTypedTime('0:30', true)).toBe('00:30');
		expect(parseTypedTime('16:30', true)).toBe('16:30');
	});
});
