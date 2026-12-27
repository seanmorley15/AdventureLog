<script lang="ts">
	import { createEventDispatcher } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { CalendarDisplayEvent } from '#lib/calendar/types.js';
	import { groupEventsByDay } from '#lib/calendar/events.js';
	import EventRow from './EventRow.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import CalendarBlank from '~icons/mdi/calendar-blank';

	interface Props {
		events?: CalendarDisplayEvent[];
		emptyMessage?: string;
		/** The first day listed: events already under way are on it. */
		from?: string;
		/** Each event opens its own page, instead of a `select` event. */
		linked?: boolean;
		/** Name the collection the events are in. Off on a collection's own page. */
		showCollections?: boolean;
	}

	let {
		events = [],
		emptyMessage = '',
		from,
		linked = false,
		showCollections = true
	}: Props = $props();

	const dispatch = createEventDispatcher<{ select: CalendarDisplayEvent }>();

	let grouped = $derived(groupEventsByDay(events, from));

	/** The collection all of a day's events are in: named once, under the day. */
	function sharedCollection(dayEvents: CalendarDisplayEvent[]): string | null {
		const { collectionId, collectionName, type } = dayEvents[0].extendedProps;
		if (!collectionId || (dayEvents.length === 1 && type === 'collection')) return null;
		return dayEvents.every((event) => event.extendedProps.collectionId === collectionId)
			? (collectionName ?? null)
			: null;
	}
</script>

{#if grouped.length === 0}
	<EmptyState
		compact
		icon={CalendarBlank}
		title={emptyMessage || $t('calendar.no_events_in_range')}
	/>
{:else}
	<div class="space-y-4">
		{#each grouped as group (group.date)}
			{@const shared = sharedCollection(group.events)}
			<section>
				<h3
					class="sticky top-0 z-10 border-b border-base-300 bg-base-100/95 py-2 text-sm font-semibold text-primary backdrop-blur-sm"
				>
					{group.label}
					{#if shared && showCollections}
						<span class="block truncate font-normal text-base-content/70">{shared}</span>
					{/if}
				</h3>
				<div class="divide-y divide-base-300/60">
					{#each group.events as event (event.id)}
						<EventRow
							{event}
							showCollection={showCollections && !shared}
							onclick={linked ? undefined : () => dispatch('select', event)}
						/>
					{/each}
				</div>
			</section>
		{/each}
	</div>
{/if}
