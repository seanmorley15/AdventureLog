import { describe, expect, it } from 'vitest';
import { sectionForTab } from './settings-sections.js';

describe('sectionForTab', () => {
	it('opens the section an older link now lives in', () => {
		expect(sectionForTab('emails', false)).toBe('security');
		expect(sectionForTab('danger', false)).toBe('security');
		expect(sectionForTab('import_export', false)).toBe('data');
		expect(sectionForTab('integrations', false)).toBe('integrations');
	});

	it('opens administration for staff only, and no section for anything unknown', () => {
		expect(sectionForTab('admin', true)).toBe('admin');
		expect(sectionForTab('admin', false)).toBeNull();
		expect(sectionForTab('nonsense', true)).toBeNull();
		expect(sectionForTab(null, true)).toBeNull();
	});
});
