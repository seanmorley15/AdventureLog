import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { BASEMAP_IDS } from '#lib';

describe('basemap ids', () => {
	it('match the list the API accepts', () => {
		const source = readFileSync(
			resolve(process.cwd(), '../backend/server/users/basemaps.py'),
			'utf-8'
		);
		const list = source.match(/BASEMAP_IDS = frozenset\(\{([\s\S]*?)\}\)/)?.[1] ?? '';
		const backendIds = [...list.matchAll(/'([^']+)'/g)].map((match) => match[1]);

		expect([...BASEMAP_IDS].sort()).toEqual(backendIds.sort());
	});
});
