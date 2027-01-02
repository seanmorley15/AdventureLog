import { describe, expect, it } from 'vitest';
import { climbsPath } from './path-guard';

// GHSA-63x4-mwhm-2rm2
describe('climbsPath', () => {
	it.each([
		'../admin/',
		'x/../../admin',
		'..\\admin',
		'%2e%2e/admin',
		'%2E./admin',
		'..%2fadmin',
		'.\t./admin',
		'../locations/42',
		'..',
		'%2e%2e/100%',
		'..?',
		'x/..#'
	])('refuses %j', (param) => {
		expect(climbsPath(param)).toBe(true);
	});

	it.each([
		'collections/6f1c/',
		'schema/v1.2/file.json',
		'integrations/strava/activities/12/gpx/',
		'auth/browser/v1/config',
		'a..b',
		'...',
		'100%',
		''
	])('allows %j', (param) => {
		expect(climbsPath(param)).toBe(false);
	});
});
