import { describe, expect, it } from 'vitest';
import { tabsThatFit } from './tabsThatFit';

describe('tabsThatFit', () => {
	const widths = [80, 100, 80, 120, 150];

	it('shows every tab when there is room, with no space kept for a menu', () => {
		expect(tabsThatFit(widths, 0, 530, 90)).toBe(5);
	});
	it('keeps room for the menu once one does not fit', () => {
		expect(tabsThatFit(widths, 0, 529, 90)).toBe(4);
		expect(tabsThatFit(widths, 0, 360, 90)).toBe(3);
	});
	it('keeps room for the name of the open tab when it is in the menu', () => {
		expect(tabsThatFit(widths, 4, 360, 90)).toBe(2);
	});
	it('always leaves one tab', () => {
		expect(tabsThatFit(widths, 0, 60, 90)).toBe(1);
	});
});
