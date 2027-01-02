import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { getMessageFormatter } from 'svelte-i18n';
import { describe, expect, it } from 'vitest';
import { intlLocale, SUPPORTED_LOCALES } from '../lib/i18n-locales';

const SRC = join(import.meta.dirname, '..');

function walk(dir: string, out: string[] = []): string[] {
	for (const entry of readdirSync(dir)) {
		const full = join(dir, entry);
		if (statSync(full).isDirectory()) walk(full, out);
		else if (/\.(svelte|ts)$/.test(entry) && !/\.test\.ts$/.test(entry)) out.push(full);
	}
	return out;
}

function flatten(obj: Record<string, unknown>, prefix = '', out = new Set<string>()) {
	for (const [key, value] of Object.entries(obj)) {
		const path = prefix ? `${prefix}.${key}` : key;
		if (value && typeof value === 'object') flatten(value as Record<string, unknown>, path, out);
		else out.add(path);
	}
	return out;
}

const en = JSON.parse(readFileSync(join(SRC, 'locales/en.json'), 'utf8'));
const defined = flatten(en);

// Matches $t('a.b'), $t("a.b"), $_('a.b') and $t(`a.b`) with a plain string literal.
// Dynamic keys (template strings with ${...}) cannot be checked statically and are skipped.
const KEY_CALL = /\$[t_]\(\s*(['"`])([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+)\1/g;

function usedKeys() {
	const used = new Map<string, string[]>();
	for (const file of walk(SRC)) {
		const text = readFileSync(file, 'utf8');
		for (const match of text.matchAll(KEY_CALL)) {
			const where = used.get(match[2]) ?? [];
			where.push(relative(SRC, file));
			used.set(match[2], where);
		}
	}
	return used;
}

describe('English translations', () => {
	const used = usedKeys();

	it('define every statically referenced key', () => {
		const missing = [...used]
			.filter(([key]) => !defined.has(key))
			.map(([key, files]) => `${key}  (${[...new Set(files)].join(', ')})`)
			.sort();

		expect(missing, 'new keys used in code but missing from locales/en.json').toEqual([]);
	});
});

function messages(obj: Record<string, unknown>, prefix = ''): [string, string][] {
	return Object.entries(obj).flatMap(([key, value]) =>
		value && typeof value === 'object'
			? messages(value as Record<string, unknown>, `${prefix}${key}.`)
			: [[prefix + key, String(value)] as [string, string]]
	);
}

describe('every language', () => {
	it('has a file, and every file is a language the app offers', () => {
		const files = readdirSync(import.meta.dirname)
			.filter((name) => name.endsWith('.json'))
			.map((name) => name.replace('.json', ''));
		expect(files.sort()).toEqual([...SUPPORTED_LOCALES].sort());
	});

	// A message with a missing brace throws when it is shown.
	it.each([...SUPPORTED_LOCALES])('has only messages that can be read: %s', (code) => {
		const texts = JSON.parse(readFileSync(join(SRC, `locales/${code}.json`), 'utf8'));
		const broken = messages(texts).filter(([, text]) => {
			try {
				getMessageFormatter(text, intlLocale(code));
				return false;
			} catch {
				return true;
			}
		});
		expect(broken).toEqual([]);
	});
});
