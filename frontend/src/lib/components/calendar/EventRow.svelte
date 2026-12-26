<!-- One event in a list of a day's events: a link, or a button when `onclick` is given. -->
<script lang="ts">
	import type { CalendarDisplayEvent } from '#lib/calendar/types.js';

	interface Props {
		event: CalendarDisplayEvent;
		/** Name the event's collection, for a list with events of several. */
		showCollection?: boolean;
		onclick?: () => void;
	}

	let { event, showCollection = false, onclick }: Props = $props();
	const details = $derived(event.extendedProps);
	const collection = $derived(
		showCollection && details.type !== 'collection' ? details.collectionName : null
	);
</script>

{#snippet content()}
	<span
		class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-lg"
		style:background-color="{event.backgroundColor}20"
		aria-hidden="true"
	>
		{details.icon}
	</span>
	<span class="min-w-0 flex-1">
		<span class="line-clamp-2 font-semibold wrap-anywhere">{details.adventureName}</span>
		{#if details.formattedTime || details.location}
			<span class="block truncate text-sm text-base-content/70">
				{#if details.formattedTime}<span class="font-medium text-base-content"
						>{details.formattedTime}</span
					>{/if}{#if details.formattedTime && details.location}{' · '}{/if}{details.location}
			</span>
		{/if}
		{#if collection}
			<span class="block truncate text-sm text-base-content/70">{collection}</span>
		{/if}
	</span>
{/snippet}

{#if onclick}
	<button
		type="button"
		class="flex w-full items-center gap-3 rounded-lg px-1 py-2 text-start transition-colors hover:bg-base-200"
		{onclick}>{@render content()}</button
	>
{:else}
	<a
		href={details.url}
		class="flex items-center gap-3 rounded-lg px-1 py-2 transition-colors hover:bg-base-200"
		>{@render content()}</a
	>
{/if}
