import { afterEach, describe, expect, it, vi } from 'vitest';
import { InvalidLinkError, normalizeLink, saveLocation } from './location-save';

function mockFetch() {
	const fetchMock = vi.fn().mockResolvedValue({
		ok: true,
		json: async () => ({ id: 'loc-1' })
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

function sentBody(fetchMock: ReturnType<typeof vi.fn>) {
	return JSON.parse(fetchMock.mock.calls[0][1].body);
}

afterEach(() => {
	vi.unstubAllGlobals();
});

describe('saveLocation', () => {
	it('never sends visits on update, so the server cannot delete them', async () => {
		const fetchMock = mockFetch();
		await saveLocation({
			location: { id: 'loc-1', name: 'West Hartford', visits: [] },
			locationToEdit: { id: 'loc-1' }
		});
		expect(fetchMock.mock.calls[0][1].method).toBe('PATCH');
		expect(sentBody(fetchMock)).not.toHaveProperty('visits');
	});

	it('never sends visits on create', async () => {
		const fetchMock = mockFetch();
		await saveLocation({ location: { name: 'New place', visits: [] } });
		expect(fetchMock.mock.calls[0][1].method).toBe('POST');
		expect(sentBody(fetchMock)).not.toHaveProperty('visits');
	});

	it('omits the category when none was chosen, so the server picks General', async () => {
		const fetchMock = mockFetch();
		await saveLocation({ location: { name: 'New place', category: null } });
		expect(sentBody(fetchMock)).not.toHaveProperty('category');
	});
});

describe('normalizeLink', () => {
	it('adds https:// to a bare address', () => {
		expect(normalizeLink('www.example.com')).toBe('https://www.example.com/');
		expect(normalizeLink('example.com/x')).toBe('https://example.com/x');
		expect(normalizeLink('example.com:8080/x')).toBe('https://example.com:8080/x');
	});

	it('keeps an http(s) link, trimmed and in its parsed form', () => {
		expect(normalizeLink('http://example.com/a?b=1')).toBe('http://example.com/a?b=1');
		expect(normalizeLink('  https://example.com  ')).toBe('https://example.com/');
	});

	it('saves what the server accepts for links the browser can read', () => {
		expect(normalizeLink('//example.com')).toBe('https://example.com/');
		expect(normalizeLink('example.com/a b')).toBe('https://example.com/a%20b');
		expect(normalizeLink('http:/example.com')).toBe('http://example.com/');
	});

	it('treats blank as no link', () => {
		expect(normalizeLink('')).toBeNull();
		expect(normalizeLink('   ')).toBeNull();
	});

	it.each(['javascript:alert(1)', 'mailto:x@y', 'ftp://example.com', 'not a url', 'hello'])(
		'throws InvalidLinkError for %s',
		(value) => {
			expect(() => normalizeLink(value)).toThrow(InvalidLinkError);
		}
	);
});

describe('saveLocation link', () => {
	it('saves a bare address with https://', async () => {
		const fetchMock = mockFetch();
		await saveLocation({ location: { name: 'Cafe', link: 'www.example.com' } });
		expect(sentBody(fetchMock).link).toBe('https://www.example.com/');
	});

	it('sends null for a cleared link', async () => {
		const fetchMock = mockFetch();
		await saveLocation({ location: { name: 'Cafe', link: '' }, locationToEdit: { id: 'loc-1' } });
		expect(sentBody(fetchMock).link).toBeNull();
	});

	it('saves nothing when the link is invalid, so the stored link survives', async () => {
		const fetchMock = mockFetch();
		await expect(
			saveLocation({
				location: { name: 'Cafe', link: 'not a url' },
				locationToEdit: { id: 'loc-1' }
			})
		).rejects.toBeInstanceOf(InvalidLinkError);
		expect(fetchMock).not.toHaveBeenCalled();
	});
});
