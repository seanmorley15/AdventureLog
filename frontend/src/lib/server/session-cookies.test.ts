import { afterEach, describe, expect, it } from 'vitest';
import { resolveSessionCookieDomain } from './session-cookies';

afterEach(() => {
	delete process.env.COOKIE_DOMAIN;
});

describe('resolveSessionCookieDomain', () => {
	it('defaults to the parent domain', () => {
		expect(resolveSessionCookieDomain('adventures.example.com')).toBe('.example.com');
	});

	it('is host-only for IPs and single-label hostnames', () => {
		expect(resolveSessionCookieDomain('192.168.1.10')).toBeUndefined();
		expect(resolveSessionCookieDomain('localhost')).toBeUndefined();
	});

	it('keeps the default when COOKIE_DOMAIN is empty', () => {
		process.env.COOKIE_DOMAIN = '  ';
		expect(resolveSessionCookieDomain('adventures.example.com')).toBe('.example.com');
	});

	it('is host-only when COOKIE_DOMAIN is host', () => {
		process.env.COOKIE_DOMAIN = 'host';
		expect(resolveSessionCookieDomain('adventures.example.com')).toBeUndefined();
		process.env.COOKIE_DOMAIN = 'HOST';
		expect(resolveSessionCookieDomain('myhost.my-tailnet.ts.net')).toBeUndefined();
	});

	it('uses an explicit COOKIE_DOMAIN as given', () => {
		process.env.COOKIE_DOMAIN = '.home.lan';
		expect(resolveSessionCookieDomain('app.home.lan')).toBe('.home.lan');
	});
});
