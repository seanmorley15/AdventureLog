import { describe, expect, it } from 'vitest';
import { drawnAsCopy, withoutDrawnCopies } from './activity-tracks.js';

describe('drawnAsCopy', () => {
	it('leaves out a day activity whose Log visit copy is drawn', () => {
		expect(drawnAsCopy({ promoted_activity: 'copy' }, new Set(['copy']))).toBe(true);
	});

	it('keeps it when the copy is not drawn, or there is none', () => {
		expect(drawnAsCopy({ promoted_activity: 'copy' }, new Set(['other']))).toBe(false);
		expect(drawnAsCopy({ promoted_activity: null }, new Set(['copy']))).toBe(false);
	});
});

describe('withoutDrawnCopies', () => {
	it('draws a logged track once', () => {
		const rows = [
			{ id: 'day', promoted_activity: 'copy' },
			{ id: 'copy', promoted_activity: null },
			{ id: 'other-day', promoted_activity: 'hidden-copy' }
		];
		expect(withoutDrawnCopies(rows).map((row) => row.id)).toEqual(['copy', 'other-day']);
	});
});
