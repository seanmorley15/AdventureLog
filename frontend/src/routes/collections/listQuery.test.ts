import { describe, expect, it } from 'vitest';
import { collectionListQuery } from './listQuery';

const q = (qs: string) => collectionListQuery(new URLSearchParams(qs));

describe('collectionListQuery', () => {
	it('keeps type and status as independent filters', () => {
		const r = q('type=trip&status=upcoming');
		expect(r.params.get('type')).toBe('trip');
		expect(r.params.get('status')).toBe('upcoming');
	});

	it('maps the legacy status=folder link to type=folder', () => {
		const r = q('status=folder');
		expect(r.type).toBe('folder');
		expect(r.status).toBe('');
		expect(r.params.get('type')).toBe('folder');
		expect(r.params.has('status')).toBe(false);
	});

	it('sorts by updated by default and Trips by status', () => {
		expect(q('').params.get('ordering')).toBe('-updated_at');
		expect(q('type=folder').params.get('ordering')).toBe('-updated_at');
		const r = q('type=trip');
		expect(r.order_by).toBe('status');
		expect(r.params.get('ordering')).toBe('status');
	});

	it('is the plain list only without a filter or another sort', () => {
		expect(q('').plain).toBe(true);
		expect(q('page=2').plain).toBe(true);
		expect(q('order_by=updated_at&order_direction=desc').plain).toBe(true);
		for (const search of ['type=folder', 'status=upcoming', 'order_by=name', 'order_direction=asc'])
			expect(q(search).plain).toBe(false);
	});

	it('respects an explicit sort for Trips', () => {
		expect(q('type=trip&order_by=name&order_direction=asc').params.get('ordering')).toBe('name');
	});
});
