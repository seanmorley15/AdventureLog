<script lang="ts">
	import { t } from 'svelte-i18n';
	import { safeHref } from '#lib/html-sanitize.js';
	import type { PhotoCredit } from '#lib/types.js';

	interface Props {
		/** One for each photo shown; those that need none are left out. */
		credits: (PhotoCredit | null | undefined)[];
		class?: string;
	}

	let { credits, class: className = '' }: Props = $props();

	/** On one line, and whoever made several of the photos only once. */
	const shown = $derived([
		...new Map(
			credits
				.filter((credit) => credit != null)
				.map((credit) => [
					credit.author ? `${credit.author} ${credit.license}` : credit.page_url,
					credit
				])
		).values()
	]);
</script>

{#if shown.length}
	<p class={['text-xs text-base-content/70 wrap-anywhere', className]}>
		{#each shown as credit, i (credit.page_url)}
			{#if i}<span aria-hidden="true">&nbsp;· </span>{/if}
			<a
				href={safeHref(credit.page_url)}
				target="_blank"
				rel="noopener noreferrer"
				class="link link-hover"
				>{!credit.author
					? $t('images.photo')
					: i
						? credit.author
						: $t('images.credit', { values: { author: credit.author } })}</a
			>,
			{#if safeHref(credit.license_url)}
				<a
					href={safeHref(credit.license_url)}
					target="_blank"
					rel="noopener noreferrer"
					class="link link-hover">{credit.license}</a
				>
			{:else}
				{credit.license}
			{/if}
		{/each}
	</p>
{/if}
