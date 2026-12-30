<!-- The first step of adding something: a map, with a card over it. On phones the card is above it. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import { page } from '$app/state';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import CalendarIcon from '~icons/mdi/calendar';
	import DialogBody from './DialogBody.svelte';

	interface Props {
		/** The day it is added to. */
		itineraryDate?: string | null;
		itineraryLabel?: string | null;
		children: Snippet;
		map: Snippet;
		footer: Snippet;
	}

	let { itineraryDate = null, itineraryLabel = null, children, map, footer }: Props = $props();

	const day = $derived(
		itineraryDate &&
			(itineraryLabel ||
				formatDisplayDate(itineraryDate, dateFormatFromUser(page.data?.user)) ||
				itineraryDate)
	);
</script>

<DialogBody fill {footer}>
	<div class="relative flex min-h-full flex-col sm:block sm:h-full">
		<div
			data-covers-map
			class="z-10 flex flex-col gap-4 p-4 sm:absolute sm:top-4 sm:start-4 sm:max-h-[calc(100%-2rem)] sm:w-96 sm:overflow-y-auto sm:rounded-box sm:border sm:border-base-300 sm:bg-base-100 sm:p-5 sm:shadow-lg"
		>
			{@render children()}
			{#if day}
				<p
					class="flex items-center gap-2 border-t border-base-300 pt-3 text-sm text-base-content/70"
				>
					<CalendarIcon class="h-4 w-4 shrink-0" />
					{$t('place_search.goes_on', { values: { day } })}
				</p>
			{/if}
		</div>
		<div class="min-h-72 flex-1 max-sm:grid sm:absolute sm:inset-0">{@render map()}</div>
	</div>
</DialogBody>
