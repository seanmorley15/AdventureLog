import { describe, expect, it } from 'vitest';
import { safeNextPath } from './safe-next';

const origin = 'https://app.example.com';

describe('safeNextPath', () => {
	it('keeps same-site paths with query and hash', () => {
		expect(safeNextPath('/locations?x=1', origin)).toBe('/locations?x=1');
		expect(safeNextPath('/a/b?x=1#h', origin)).toBe('/a/b?x=1#h');
	});

	it.each([
		['//evil.com'],
		['/\\evil.com'],
		['/\tevil.com'],
		['/%09/evil.com'.replace('%09', '\t')],
		['/.//evil.com'],
		['/a/..//evil.com'],
		['/%2e//evil.com'],
		['https://evil.com'],
		['evil.com'],
		[''],
		[null]
	])('rejects %j', (value) => {
		expect(safeNextPath(value, origin)).toBeNull();
	});
});
