import { Marked, Renderer, type Tokens } from 'marked';

import {
	balanceTags,
	decodeEntities,
	escapeHtml,
	isSafeImageSrc,
	isSafeUrl,
	sanitizeHtml,
	WEB_LINK
} from './html-sanitize';

export { escapeHtml, isSafeUrl };

/**
 * Markdown for text other people wrote (notes, descriptions).
 *
 * It needs no DOM, so the server render and the browser render are identical: Svelte does
 * not repair an {@html} block that differs after hydration, and DOMPurify cannot run on
 * the server. Raw HTML goes through `sanitizeHtml`: formatting, tables, images and safe
 * inline styles are kept, anything else is shown as text. Links or images with an unsafe
 * scheme lose their address. Links to other websites open in a new tab, so a reader keeps
 * their place; in-app, mailto and tel links stay in the same tab.
 */
const safeMarked = new Marked({
	gfm: true,
	async: false,
	walkTokens(token) {
		if (token.type === 'link') {
			const link = token as Tokens.Link;
			if (!isSafeUrl(link.href)) link.href = '#';
		} else if (token.type === 'image') {
			const image = token as Tokens.Image;
			if (!isSafeImageSrc(image.href)) image.href = '#';
		} else if (token.type === 'text') {
			// After a raw <code>, <pre> or <kbd>, marked calls the text escaped already and writes it as
			// it is, so an unfinished tag in it (`<img onerror=…`) would reach the page.
			(token as Tokens.Text).escaped = false;
		}
	},
	renderer: {
		html(token: Tokens.HTML | Tokens.Tag) {
			return sanitizeHtml(token.text);
		},
		link(this: Renderer, token: Tokens.Link) {
			const html = Renderer.prototype.link.call(this, token);
			if (!WEB_LINK.test(token.href) || !html.startsWith('<a ')) return html;
			return `<a target="_blank" rel="noopener noreferrer" ${html.slice(3)}`;
		},
		image(this: Renderer, token: Tokens.Image) {
			// marked puts the alt text in the attribute as it is, so a quote in it could add an onerror.
			const alt = token.tokens
				? this.parser.parseInline(token.tokens, this.parser.textRenderer)
				: token.text;
			const text = escapeHtml(decodeEntities(alt));
			return Renderer.prototype.image.call(this, { ...token, tokens: undefined, text } as never);
		}
	}
});

export function renderMarkdown(value: string | null | undefined): string {
	if (!value) return '';
	return balanceTags(safeMarked.parse(String(value)) as string);
}

/**
 * Plain text from an HTML fragment, for showing a third-party description as text.
 *
 * The result has its entities decoded, so `<` and `>` can appear in it: it is text, not
 * sanitized HTML. Render it with `{…}`, never `{@html}`.
 */
export function htmlToText(value: string | null | undefined): string {
	if (!value) return '';
	return String(value)
		.replace(/<(script|style)[\s\S]*?<\/\1\s*>/gi, ' ')
		.replace(/<br\s*\/?>/gi, '\n')
		.replace(/<\/(p|div|li|h[1-6])\s*>/gi, '\n')
		.replace(/<[^>]*>/g, '')
		.replace(/&nbsp;/g, ' ')
		.replace(/&lt;/g, '<')
		.replace(/&gt;/g, '>')
		.replace(/&quot;/g, '"')
		.replace(/&#39;/g, "'")
		.replace(/&amp;/g, '&')
		.replace(/[ \t]+/g, ' ')
		.replace(/\n\s*\n\s*/g, '\n\n')
		.trim();
}

const MARKDOWN_PATTERNS: Array<[RegExp, string]> = [
	[/!\[.*?\]\(.*?\)/g, ''],
	[/\[([^\]]+)\]\([^)]+\)/g, '$1'],
	[/#{1,6}\s*/g, ''],
	[/\*\*([^*]+)\*\*/g, '$1'],
	[/\*([^*]+)\*/g, '$1'],
	[/`([^`]+)`/g, '$1']
];

export function stripMarkdown(value: string | null | undefined, maxLength = 200): string {
	if (!value) return '';
	let text = String(value);
	for (const [pattern, replacement] of MARKDOWN_PATTERNS) {
		text = text.replace(pattern, replacement);
	}
	text = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
	text = text.replace(/\n{3,}/g, '\n\n').trim();
	if (text.length > maxLength) {
		return `${text.slice(0, maxLength - 3)}...`;
	}
	return text;
}
