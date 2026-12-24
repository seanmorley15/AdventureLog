import { describe, expect, it } from 'vitest';
import { formSnapshot } from './form-draft';

describe('formSnapshot', () => {
	it('is the same for an empty field however it is written', () => {
		expect(formSnapshot({ name: '', date: null, rating: NaN, link: undefined })).toBe(
			formSnapshot({ name: null, date: '', rating: null, link: '' })
		);
	});

	it('changes when a field, or something inside a list, changes', () => {
		const before = formSnapshot({ name: 'Packing', items: [{ name: 'Socks', is_checked: false }] });
		expect(
			formSnapshot({ name: 'Packing!', items: [{ name: 'Socks', is_checked: false }] })
		).not.toBe(before);
		expect(
			formSnapshot({ name: 'Packing', items: [{ name: 'Socks', is_checked: true }] })
		).not.toBe(before);
	});

	it('keeps zero and false apart from empty', () => {
		expect(formSnapshot({ price: 0 })).not.toBe(formSnapshot({ price: null }));
		expect(formSnapshot({ private: false })).not.toBe(formSnapshot({ private: null }));
	});
});
