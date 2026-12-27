<script lang="ts">
	import CalendarIcon from '~icons/mdi/calendar';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t } from 'svelte-i18n';
	import MapMarkerIcon from '~icons/mdi/map-marker';
	import ClockIcon from '~icons/mdi/clock';
	import OpenInNew from '~icons/mdi/open-in-new';
	import FolderIcon from '~icons/mdi/folder';
	import { renderMarkdown } from '#lib/markdown.js';
	import type { CalendarDisplayEvent } from '#lib/calendar/types.js';

	interface Props {
		show?: boolean;
		event?: CalendarDisplayEvent | null;
		onClose: () => void;
		timezoneMode?: 'event' | 'local' | 'trip';
		userTimezone?: string;
	}

	let {
		show = false,
		event = null,
		onClose,
		timezoneMode = 'event',
		userTimezone = ''
	}: Props = $props();

	let detailUrl = $derived(event?.extendedProps?.url || '');
	const details = $derived(event?.extendedProps);
	const title = $derived(details?.adventureName || event?.title || '');
	// One word for what it is, and the collection it is in unless that is what it is.
	const subtitle = $derived(
		[
			details?.type ? $t(`calendar.one_${details.type}`) : $t('calendar.event'),
			details?.type !== 'collection' && details?.collectionName !== title
				? details?.collectionName
				: null
		]
			.filter(Boolean)
			.join(' · ')
	);
	const collectionUrl = $derived(
		details?.collectionId ? `/collections/${details.collectionId}` : null
	);
</script>

{#if show && event}
	<AppDialog
		icon={CalendarIcon}
		title={[details?.icon, title].filter(Boolean).join(' ')}
		{subtitle}
		{onClose}
	>
		<div class="space-y-4">
			<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<div class="rounded-box bg-base-200/60">
					<div class="p-4">
						<div class="flex items-start gap-3">
							<ClockIcon class="w-6 h-6 text-primary shrink-0" />
							<div>
								<div class="font-semibold">
									{event.extendedProps.formattedStart}
									{#if event.extendedProps.formattedEnd !== event.extendedProps.formattedStart}
										→ {event.extendedProps.formattedEnd}
									{/if}
								</div>
								<div class="text-xs text-base-content/70 mt-1">
									{#if event.extendedProps.isAllDay}
										{$t('calendar.all_day')}
									{:else}
										{event.extendedProps.timezoneLabel ||
											(timezoneMode === 'local'
												? `${$t('calendar.your timezone')} (${userTimezone})`
												: `${$t('calendar.event timezone')} (${event.extendedProps.timezone || userTimezone})`)}
									{/if}
								</div>
							</div>
						</div>
					</div>
				</div>

				{#if event.extendedProps?.location}
					<div class="rounded-box bg-base-200/60">
						<div class="p-4">
							<div class="flex items-start gap-3">
								<MapMarkerIcon class="w-6 h-6 text-primary shrink-0" />
								<div>
									<div class="font-semibold">{event.extendedProps.location}</div>
									{#if event.extendedProps.route}
										<div class="text-sm text-base-content/70">{event.extendedProps.route}</div>
									{/if}
								</div>
							</div>
						</div>
					</div>
				{/if}
			</div>

			{#if event.extendedProps?.description}
				<div class="rounded-box bg-base-200/60">
					<div class="p-4">
						<div class="font-semibold mb-2">{$t('adventures.description')}</div>
						<article class="prose max-w-none prose-sm">
							{@html renderMarkdown(event.extendedProps.description)}
						</article>
					</div>
				</div>
			{/if}
		</div>
		{#snippet footer()}
			{#if collectionUrl && collectionUrl !== detailUrl}
				<a href={collectionUrl} class="btn btn-outline">
					<FolderIcon class="h-4 w-4" />
					{$t('calendar.view_collection')}
				</a>
			{/if}
			{#if detailUrl}
				<a href={detailUrl} class="btn btn-primary">
					<OpenInNew class="h-4 w-4" />
					{$t('map.view_details')}
				</a>
			{/if}
		{/snippet}
	</AppDialog>
{/if}
