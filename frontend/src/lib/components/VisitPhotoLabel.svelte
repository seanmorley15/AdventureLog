<script lang="ts">
	import type { ContentImage } from '#lib/types.js';
	import { visitPhotoDay } from '#lib/images.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { page } from '$app/state';
	import { t } from 'svelte-i18n';

	/** A gallery photo; the label shows only for a visit's photo (`image.visit`). */
	let { image }: { image: ContentImage } = $props();

	const day = $derived(visitPhotoDay(image));
	const label = $derived(day ? formatDisplayDate(day, dateFormatFromUser(page.data?.user)) : '');
</script>

{#if label}
	<span
		class="pointer-events-none absolute bottom-1.5 start-1.5 z-10 rounded-sm bg-black/55 px-1.5 py-0.5 text-[10px] font-medium text-white"
		title={$t('visits.photo_from_visit', { values: { date: label } })}
	>
		{label}
	</span>
{/if}
