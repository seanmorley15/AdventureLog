<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { CalendarEventType } from '#lib/calendar/types.js';
	import { CALENDAR_EVENT_COLORS, CALENDAR_EVENT_TYPES } from '#lib/calendar/events.js';
	import FilterSection from '#lib/components/shared/FilterSection.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';
	import ClockOutline from '~icons/mdi/clock-outline';
	import Magnify from '~icons/mdi/magnify';
	import Tag from '~icons/mdi/tag';

	interface Props {
		search: string;
		timezoneMode: 'event' | 'local';
		activeTypes: Set<CalendarEventType>;
		/** Events per type in what is shown, before any filter. */
		counts: Partial<Record<CalendarEventType, number>>;
		onToggleType: (type: CalendarEventType) => void;
	}

	let {
		search = $bindable(),
		timezoneMode = $bindable(),
		activeTypes,
		counts,
		onToggleType
	}: Props = $props();

	const typeLabels: Record<CalendarEventType, string> = {
		visit: 'calendar.type_visit',
		location: 'calendar.type_visit',
		transportation: 'calendar.type_transportation',
		lodging: 'calendar.type_lodging',
		collection: 'calendar.type_collection',
		note: 'calendar.type_note',
		checklist: 'calendar.type_checklist',
		stop: 'calendar.type_stop',
		activity: 'calendar.type_activity'
	};
</script>

<FilterSection title={$t('navbar.search')} icon={Magnify}>
	<input
		type="search"
		class="input w-full"
		placeholder={$t('calendar.search_placeholder')}
		aria-label={$t('calendar.search_placeholder')}
		bind:value={search}
	/>
</FilterSection>

<FilterSection title={$t('calendar.event_types')} icon={Tag}>
	<div>
		{#each CALENDAR_EVENT_TYPES as type (type)}
			<label class="filter-option">
				<input
					type="checkbox"
					class="checkbox checkbox-primary"
					checked={activeTypes.has(type)}
					disabled={activeTypes.size === 1 && activeTypes.has(type)}
					onchange={() => onToggleType(type)}
				/>
				<span
					class="h-2.5 w-2.5 shrink-0 rounded-full"
					style:background-color={CALENDAR_EVENT_COLORS[type]}
				></span>
				<span class="min-w-0 flex-1 text-sm">{$t(typeLabels[type])}</span>
				<span class="text-sm text-base-content/70">{counts[type] || 0}</span>
			</label>
		{/each}
	</div>
</FilterSection>

<FilterSection title={$t('calendar.timezone_display')} icon={ClockOutline}>
	<SegmentedControl
		label={$t('calendar.timezone_display')}
		options={[
			{ value: 'event', label: $t('collections.event_timezone') },
			{ value: 'local', label: $t('collections.local_timezone') }
		]}
		value={timezoneMode}
		onChange={(mode) => (timezoneMode = mode)}
	/>
</FilterSection>
