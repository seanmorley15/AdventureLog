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
</script>

{#each credits.filter((credit) => credit != null) as credit}
	<p class={['text-xs text-base-content/70 wrap-anywhere', className]}>
		<a href={safeHref(credit.page_url)} target="_blank" rel="noopener noreferrer" class="link"
			>{credit.author
				? $t('images.credit', { values: { author: credit.author } })
				: $t('images.photo')}</a
		>,
		{#if safeHref(credit.license_url)}
			<a href={safeHref(credit.license_url)} target="_blank" rel="noopener noreferrer" class="link"
				>{credit.license}</a
			>
		{:else}
			{credit.license}
		{/if}
	</p>
{/each}
