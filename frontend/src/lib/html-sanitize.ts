/**
 * An allowlist sanitizer for the raw HTML people put in notes and descriptions.
 *
 * It needs no DOM, so the server render and the browser render are the same string (Svelte
 * does not repair an {@html} block that differs after hydration, and DOMPurify cannot run on
 * the server). Each tag it keeps is rebuilt from scratch: only known elements, only the
 * attributes listed for them, every value checked after its entities are decoded and then
 * escaped again, so the browser reads exactly the value that was checked. Anything else (a
 * script, an iframe, an event handler, a tag it cannot parse) is shown as text, and comments
 * are dropped.
 *
 * `style` is kept for layout and colour (borders, padding, alignment, fonts), but not for
 * anything that could load a resource or lift the text out of its box over the rest of the
 * page: no url(), no positioning, no transforms, no negative margins.
 */

const HTML_ESCAPES: Record<string, string> = {
	'&': '&amp;',
	'<': '&lt;',
	'>': '&gt;',
	'"': '&quot;',
	"'": '&#39;'
};

export function escapeHtml(value: string): string {
	return value.replace(/[&<>"']/g, (char) => HTML_ESCAPES[char]);
}

const SAFE_URL_SCHEMES = new Set(['http', 'https', 'mailto', 'tel']);
const NAMED_ENTITIES: Record<string, string> = {
	amp: '&',
	lt: '<',
	gt: '>',
	quot: '"',
	apos: "'",
	colon: ':',
	semi: ';',
	comma: ',',
	period: '.',
	sol: '/',
	bsol: '\\',
	lpar: '(',
	rpar: ')',
	excl: '!',
	num: '#',
	nbsp: ' ',
	tab: '\t',
	newline: '\n'
};

/** A key of a lookup table, never one it inherits (`constructor`, `toString`, ...). */
function own<T>(table: Record<string, T>, key: string): T | undefined {
	return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : undefined;
}

function codePoint(value: number): string {
	return value > 0 && value <= 0x10ffff ? String.fromCodePoint(value) : '�';
}

/** Undo the entities a browser would decode in an attribute value. */
export function decodeEntities(value: string): string {
	return value.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);?/gi, (entity, body: string) => {
		if (body[0] === '#') {
			const hex = body[1] === 'x' || body[1] === 'X';
			return codePoint(parseInt(body.slice(hex ? 2 : 1), hex ? 16 : 10));
		}
		return own(NAMED_ENTITIES, body.toLowerCase()) ?? entity;
	});
}

/**
 * Whether a link or image address may be put in an href/src. Relative addresses and
 * http(s), mailto and tel are fine; javascript:, data:, vbscript: and anything else are not.
 * Entities and the control characters a browser ignores inside a scheme are undone first,
 * so `java&#x09;script:` or `javascript&colon;` cannot slip through.
 */
export function isSafeUrl(href: string | null | undefined): boolean {
	if (!href) return false;
	// eslint-disable-next-line no-control-regex
	const decoded = decodeEntities(href).replace(/[\u0000- \u007f-\u009f]/g, '');
	const scheme = /^([a-z][a-z0-9+.-]*):/i.exec(decoded);
	if (!scheme) return true; // relative path, fragment or query
	return SAFE_URL_SCHEMES.has(scheme[1].toLowerCase());
}

/** A record's link for an `href`, or undefined (no link) when it is not safe to open. */
export function safeHref(link: string | null | undefined): string | undefined {
	return link && isSafeUrl(link) ? link : undefined;
}

/** Raster images inlined as base64 (charts pasted into a note). SVG is left out: it can script. */
const DATA_IMAGE = /^data:image\/(png|jpe?g|gif|webp|avif|bmp);base64,[a-z0-9+/=\s]+$/i;

/** An image address: a safe web or relative URL, or an inline raster image. */
export function isSafeImageSrc(src: string | null | undefined): boolean {
	if (!src) return false;
	if (DATA_IMAGE.test(decodeEntities(src).trim())) return true;
	return isSafeUrl(src) && !/^\s*(mailto|tel):/i.test(decodeEntities(src));
}

/** Links to other websites open in a new tab, so a reader keeps their place. */
export const WEB_LINK = /^(https?:)?\/\//i;

type AttrCheck = (value: string) => string | null;

const matches =
	(pattern: RegExp): AttrCheck =>
	(value) =>
		pattern.test(value.trim()) ? value.trim() : null;
const anyText: AttrCheck = (value) => value;
const flag: AttrCheck = () => '';
const url: AttrCheck = (value) => (isSafeUrl(value) ? value.trim() : null);
const imageSrc: AttrCheck = (value) => (isSafeImageSrc(value) ? value.trim() : null);
const size = matches(/^\d{1,4}(\.\d+)?(px|%)?$/i);
const count = matches(/^\d{1,3}$/);
const align = matches(/^(left|right|center|justify)$/i);

const GLOBAL_ATTRS: Record<string, AttrCheck> = {
	style: (value) => sanitizeStyle(value),
	title: anyText,
	lang: matches(/^[a-z]{2,3}(-[a-z0-9]{2,8})*$/i),
	dir: matches(/^(ltr|rtl|auto)$/i)
};

const TABLE_CELL: Record<string, AttrCheck> = {
	colspan: count,
	rowspan: count,
	align,
	valign: matches(/^(top|middle|bottom|baseline)$/i),
	width: size,
	height: size
};

const BLOCK: Record<string, AttrCheck> = { align };

/** The elements kept, each with the attributes it may carry besides the global ones. */
const ALLOWED: Record<string, Record<string, AttrCheck>> = {
	a: { href: url },
	abbr: {},
	b: {},
	bdi: {},
	bdo: {},
	blockquote: { cite: url },
	br: {},
	caption: BLOCK,
	center: {},
	cite: {},
	code: {},
	col: { span: count, width: size },
	colgroup: { span: count, width: size },
	dd: {},
	del: { cite: url },
	details: { open: flag },
	dfn: {},
	div: BLOCK,
	dl: {},
	dt: {},
	em: {},
	figcaption: {},
	figure: {},
	font: {
		color: matches(/^#?[a-z0-9]{1,20}$/i),
		size: matches(/^[+-]?[1-7]$/),
		face: matches(/^[\w\s,'"-]{1,100}$/)
	},
	h1: BLOCK,
	h2: BLOCK,
	h3: BLOCK,
	h4: BLOCK,
	h5: BLOCK,
	h6: BLOCK,
	hr: {},
	i: {},
	img: {
		src: imageSrc,
		alt: anyText,
		width: size,
		height: size,
		loading: matches(/^(lazy|eager)$/i)
	},
	ins: { cite: url },
	kbd: {},
	li: { value: count },
	mark: {},
	ol: { start: count, reversed: flag, type: matches(/^[1aAiI]$/) },
	p: BLOCK,
	pre: {},
	q: { cite: url },
	rp: {},
	rt: {},
	ruby: {},
	s: {},
	samp: {},
	small: {},
	span: {},
	strike: {},
	strong: {},
	sub: {},
	summary: {},
	sup: {},
	table: {
		align,
		width: size,
		border: count,
		cellpadding: count,
		cellspacing: count
	},
	tbody: BLOCK,
	td: TABLE_CELL,
	tfoot: BLOCK,
	th: { ...TABLE_CELL, scope: matches(/^(row|col|rowgroup|colgroup)$/i) },
	thead: BLOCK,
	time: { datetime: anyText },
	tr: BLOCK,
	u: {},
	ul: {},
	var: {},
	wbr: {}
};

const VOID_ELEMENTS = new Set(['br', 'col', 'hr', 'img', 'wbr']);

/** CSS properties kept in a `style` attribute. Nothing here can move an element out of flow. */
const STYLE_PROPERTIES = new Set([
	'align-content',
	'align-items',
	'align-self',
	'aspect-ratio',
	'background',
	'background-color',
	'border',
	'border-bottom',
	'border-bottom-color',
	'border-bottom-style',
	'border-bottom-width',
	'border-collapse',
	'border-color',
	'border-left',
	'border-left-color',
	'border-left-style',
	'border-left-width',
	'border-radius',
	'border-right',
	'border-right-color',
	'border-right-style',
	'border-right-width',
	'border-spacing',
	'border-style',
	'border-top',
	'border-top-color',
	'border-top-style',
	'border-top-width',
	'border-width',
	'box-shadow',
	'box-sizing',
	'caption-side',
	'clear',
	'color',
	'column-gap',
	'display',
	'empty-cells',
	'flex',
	'flex-basis',
	'flex-direction',
	'flex-grow',
	'flex-shrink',
	'flex-wrap',
	'float',
	'font',
	'font-family',
	'font-size',
	'font-style',
	'font-variant',
	'font-weight',
	'gap',
	'grid-column',
	'grid-row',
	'grid-template-columns',
	'grid-template-rows',
	'height',
	'justify-content',
	'letter-spacing',
	'line-height',
	'list-style',
	'list-style-position',
	'list-style-type',
	'margin',
	'margin-bottom',
	'margin-left',
	'margin-right',
	'margin-top',
	'max-height',
	'max-width',
	'min-height',
	'min-width',
	'object-fit',
	'opacity',
	'overflow',
	'overflow-wrap',
	'overflow-x',
	'overflow-y',
	'padding',
	'padding-bottom',
	'padding-left',
	'padding-right',
	'padding-top',
	'row-gap',
	'table-layout',
	'text-align',
	'text-decoration',
	'text-decoration-color',
	'text-decoration-line',
	'text-decoration-style',
	'text-indent',
	'text-overflow',
	'text-shadow',
	'text-transform',
	'vertical-align',
	'white-space',
	'width',
	'word-break',
	'word-spacing'
]);

const STYLE_FUNCTIONS = new Set([
	'calc',
	'clamp',
	'hsl',
	'hsla',
	'hwb',
	'lab',
	'lch',
	'linear-gradient',
	'max',
	'min',
	'oklab',
	'oklch',
	'radial-gradient',
	'repeat',
	'rgb',
	'rgba',
	'var'
]);

/** Characters a kept CSS value may use: no backslash escapes, no `@`, `<`, `;`, `:` or `{`. */
const STYLE_VALUE = /^[\w\s#%.,()'"+\-/*]+$/;

/**
 * Keep the declarations of a `style` value that only lay out or colour the text. Returns null
 * when nothing is left. Comments and CSS escapes reject the whole value, since they are the
 * usual way to hide a property or function name.
 */
export function sanitizeStyle(raw: string): string | null {
	const style = raw.trim();
	if (!style || style.length > 4000 || /\\|\/\*|\*\//.test(style)) return null;
	const kept: string[] = [];
	for (const declaration of style.split(';')) {
		const colon = declaration.indexOf(':');
		if (colon < 0) continue;
		const property = declaration.slice(0, colon).trim().toLowerCase();
		let value = declaration
			.slice(colon + 1)
			.trim()
			.replace(/\s*!important$/i, '');
		if (!STYLE_PROPERTIES.has(property) || !value || !STYLE_VALUE.test(value)) continue;
		const functions = [...value.matchAll(/([a-z-]+)\s*\(/gi)].map((m) => m[1].toLowerCase());
		if (functions.some((name) => !STYLE_FUNCTIONS.has(name))) continue;
		if ((value.match(/"/g) ?? []).length % 2 || (value.match(/'/g) ?? []).length % 2) continue;
		// A negative margin can pull the text over the page around it.
		if (property.startsWith('margin') && /(^|[\s(,*/])-/.test(value)) continue;
		value = value.replace(/\s+/g, ' ');
		kept.push(`${property}: ${value}`);
	}
	return kept.length ? kept.join('; ') : null;
}

const TAG =
	/<(\/?)([a-z][a-z0-9]*)((?:\s+[^\s"'>/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'=<>`]+))?)*)\s*\/?>/iy;
const ATTRIBUTE = /([^\s"'>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?/g;
const ENTITY = /&(#x[0-9a-f]+|#\d+|[a-z][a-z0-9]*);/iy;

function rebuildTag(closing: boolean, name: string, rawAttributes: string): string {
	if (closing) return VOID_ELEMENTS.has(name) ? '' : `</${name}>`;
	const allowed = own(ALLOWED, name) ?? {};
	const attributes: string[] = [];
	const seen = new Set<string>();
	let href: string | null = null;
	for (const match of rawAttributes.matchAll(ATTRIBUTE)) {
		const attribute = match[1].toLowerCase();
		// The browser keeps the first of two same-named attributes, so do the same.
		if (seen.has(attribute)) continue;
		seen.add(attribute);
		const check = own(allowed, attribute) ?? own(GLOBAL_ATTRS, attribute);
		if (!check) continue;
		const value = check(decodeEntities(match[2] ?? match[3] ?? match[4] ?? ''));
		if (value === null) continue;
		if (attribute === 'href') href = value;
		attributes.push(check === flag ? attribute : `${attribute}="${escapeHtml(value)}"`);
	}
	if (name === 'a' && href && WEB_LINK.test(href)) {
		attributes.unshift('target="_blank"', 'rel="noopener noreferrer"');
	}
	return `<${name}${attributes.map((a) => ` ${a}`).join('')}>`;
}

/** Sanitize a fragment of HTML: keep allowed tags, show the rest as text. */
export function sanitizeHtml(html: string): string {
	let out = '';
	let i = 0;
	while (i < html.length) {
		const char = html[i];
		if (char === '<') {
			if (html.startsWith('<!--', i)) {
				const end = html.indexOf('-->', i + 4);
				if (end >= 0) {
					i = end + 3;
					continue;
				}
			}
			TAG.lastIndex = i;
			const tag = TAG.exec(html);
			if (tag && own(ALLOWED, tag[2].toLowerCase())) {
				out += rebuildTag(tag[1] === '/', tag[2].toLowerCase(), tag[3]);
				i = TAG.lastIndex;
				continue;
			}
			out += '&lt;';
		} else if (char === '&') {
			ENTITY.lastIndex = i;
			const entity = ENTITY.exec(html);
			out += entity ? entity[0] : '&amp;';
			if (entity) {
				i = ENTITY.lastIndex;
				continue;
			}
		} else {
			out += HTML_ESCAPES[char] ?? char;
		}
		i += 1;
	}
	return out;
}

const OUTPUT_TAG = /<(\/?)([a-z][a-z0-9]*)\b[^>]*>/gi;
const OUTPUT_VOIDS = new Set([...VOID_ELEMENTS, 'input']);

/**
 * Pair up the tags of rendered, already-sanitized HTML: drop a closing tag with no open
 * element to close, and close whatever is still open at the end. The server inlines this
 * HTML into the page, so a stray `</div>` would otherwise close the page's own container and
 * an unclosed `<table>` would swallow what follows the note.
 */
export function balanceTags(html: string): string {
	const open: string[] = [];
	const out = html.replace(OUTPUT_TAG, (tag, closing: string, rawName: string) => {
		const name = rawName.toLowerCase();
		if (OUTPUT_VOIDS.has(name)) return closing ? '' : tag;
		if (!closing) {
			open.push(name);
			return tag;
		}
		const at = open.lastIndexOf(name);
		if (at < 0) return '';
		const inner = open.splice(at).slice(1).reverse();
		return inner.map((n) => `</${n}>`).join('') + tag;
	});
	return (
		out +
		open
			.reverse()
			.map((n) => `</${n}>`)
			.join('')
	);
}
