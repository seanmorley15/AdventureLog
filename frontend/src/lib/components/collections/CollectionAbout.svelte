<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Collection } from '#lib/types.js';
	import { isSafeUrl, renderMarkdown, stripMarkdown } from '#lib/markdown.js';
	import LinkVariant from '~icons/mdi/link-variant';

	/** What the owner wrote about the collection: its description, two lines at first, and its link. */
	let { collection }: { collection: Collection } = $props();

	let expanded = $state(false);
	let cut = $state(false);

	const summary = $derived(stripMarkdown(collection.description, 2000));
	const linkHost = $derived.by(() => {
		if (!collection.link || !isSafeUrl(collection.link)) return null;
		try {
			return new URL(collection.link).hostname.replace(/^www\./, '') || null;
		} catch {
			return null;
		}
	});
</script>

{#if summary}
	{#if expanded}
		<div class="prose prose-sm max-w-none wrap-anywhere">
			{@html renderMarkdown(collection.description)}
		</div>
	{:else}
		<p
			class="line-clamp-2 text-sm wrap-anywhere text-base-content/80"
			{@attach (node) => {
				void summary;
				const measure = () => (cut = node.scrollHeight > node.clientHeight + 1);
				const observer = new ResizeObserver(measure);
				observer.observe(node);
				return () => observer.disconnect();
			}}
		>
			{summary}
		</p>
	{/if}
{/if}
{#if linkHost || (summary && (cut || expanded))}
	<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
		{#if summary && (cut || expanded)}
			<button
				type="button"
				class="link link-hover py-1 text-sm font-medium text-primary"
				aria-expanded={expanded}
				onclick={() => (expanded = !expanded)}
			>
				{expanded ? $t('collection.show_less') : $t('collection.show_more')}
			</button>
		{/if}
		{#if linkHost}
			<a
				href={collection.link}
				target="_blank"
				rel="noopener noreferrer"
				class="btn btn-sm max-w-full gap-1.5"
			>
				<LinkVariant class="h-4 w-4 shrink-0" />
				<span class="truncate">{linkHost}</span>
			</a>
		{/if}
	</div>
{/if}
