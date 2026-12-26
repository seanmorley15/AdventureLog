import { describe, expect, it } from 'vitest';
import { matchingActions } from './actions.js';

const titles: Record<string, string> = { 'search.actions.map': 'Ir al mapa' };
const ids = (query: string) =>
	matchingActions(query, (key) => titles[key] ?? key).map((action) => action.id);

describe('matchingActions', () => {
	it('offers the page a word stands for, also while it is typed', () => {
		expect(ids('settings')).toEqual(['settings']);
		expect(ids('sett')).toEqual(['settings']);
		expect(ids('Trips ')).toEqual(['collections']);
	});

	it('knows the pages by their name in the chosen language', () => {
		expect(ids('mapa')).toEqual(['map']);
	});

	it('stays out of the way of a search for something else', () => {
		expect(ids('map of japan')).toEqual([]);
		expect(ids('japan')).toEqual([]);
		expect(ids('s')).toEqual([]);
		expect(ids('')).toEqual([]);
	});
});
