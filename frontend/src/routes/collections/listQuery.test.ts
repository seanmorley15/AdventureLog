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

	it('defaults to most recently updated when nothing is chosen', () => {
		expect(q('').params.get('ordering')).toBe('-updated_at');
	});

	it('sorts Trips by status when no sort was chosen', () => {
		const r = q('type=trip');
		expect(r.order_by).toBe('status');
		expect(r.params.get('ordering')).toBe('status');
	});

	it('respects an explicit sort for Trips', () => {
		expect(q('type=trip&order_by=name&order_direction=asc').params.get('ordering')).toBe('name');
	});

	it('does not default to status for other types', () => {
		expect(q('type=folder').params.get('ordering')).toBe('-updated_at');
	});
});
