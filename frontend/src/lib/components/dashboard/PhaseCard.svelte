<!-- The first thing on the dashboard: the trip that matters now, or what to do without one. -->
<script lang="ts">
	import type { Component } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { CalendarDisplayEvent } from '#lib/calendar/types.js';
	import { tripDayOf } from '#lib/collections/plan.js';
	import type { DashboardPhase } from '#lib/dashboard.js';
	import { formatDisplayDate, type DateFormatPreference } from '#lib/dateFormat.js';
	import type { SlimCollection } from '#lib/types.js';
	import EventRow from '../calendar/EventRow.svelte';
	import Airplane from '~icons/mdi/airplane';
	import CalendarClock from '~icons/mdi/calendar-clock';
	import ChevronRight from '~icons/mdi/chevron-right';
	import CompassRose from '~icons/mdi/compass-rose';
	import Earth from '~icons/mdi/earth';
	import Flag from '~icons/mdi/flag-checkered';
	import FolderMultiple from '~icons/mdi/folder-multiple';
	import MapMarkerPlus from '~icons/mdi/map-marker-plus';
	import Plus from '~icons/mdi/plus';

	interface Props {
		phase: DashboardPhase;
		/** What the active trip has planned today. */
		today: CalendarDisplayEvent[];
		dateFormat: DateFormatPreference;
	}

	let { phase, today, dateFormat }: Props = $props();

	const trip = $derived('trip' in phase ? phase.trip : null);
	const progress = $derived(trip && phase.kind === 'active' ? tripDayOf(trip) : null);
	const href = $derived(
		trip
			? `/collections/${trip.id}${progress ? `?view=itinerary&day=${progress.day}` : ''}`
			: undefined
	);

	const status: { text: string; icon: Component<any>; tone: string } = $derived.by(() => {
		if (phase.kind === 'active') {
			const text = progress
				? $t('cards.day_of', { values: { day: progress.day, total: progress.total } })
				: $t('dashboard.hero_trip_on_the_road');
			return { text, icon: Airplane, tone: 'badge-success' };
		}
		if (phase.kind === 'recent') {
			return { text: $t('dashboard.welcome_back'), icon: Flag, tone: 'badge-primary' };
		}
		const text = $t('cards.in_days', { values: { count: trip?.days_until_start ?? 0 } });
		return { text, icon: CalendarClock, tone: 'badge-info' };
	});

	const steps = [
		{ href: '/locations?new=1', key: 'location', icon: MapMarkerPlus },
		{ href: '/collections?new=1', key: 'collection', icon: FolderMultiple },
		{ href: '/worldtravel', key: 'world', icon: Earth }
	];

	function cover(collection: SlimCollection): string | null {
		return (
			collection.primary_image?.image ??
			collection.location_images?.find((image) => image?.image)?.image ??
			null
		);
	}

	function dates(collection: SlimCollection): string {
		return [collection.start_date, collection.end_date]
			.filter(Boolean)
			.map((date) => formatDisplayDate(date, dateFormat, { timeZone: 'UTC' }))
			.join(' – ');
	}
</script>

<section
	class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-md"
	aria-labelledby="dashboard-lead"
>
	{#if trip}
		{@const image = cover(trip)}
		<a
			{href}
			class="group relative flex h-44 flex-col justify-end overflow-hidden sm:h-72 {image
				? 'bg-base-200'
				: 'bg-linear-to-b from-primary/5 to-primary/20'}"
		>
			{#if image}
				<img
					src={image}
					alt=""
					class="absolute inset-0 h-full w-full object-cover transition-transform duration-500 motion-safe:group-hover:scale-105"
				/>
			{/if}
			<div
				class="relative p-4 sm:p-6 {image
					? 'bg-linear-to-t from-black/80 via-black/45 to-transparent pt-16 text-white sm:pt-24'
					: ''}"
			>
				<span class="badge gap-1.5 font-semibold shadow-xs {status.tone}">
					<status.icon class="h-4 w-4" />
					{status.text}
				</span>
				<h2
					id="dashboard-lead"
					class="mt-2 line-clamp-2 text-2xl font-bold wrap-anywhere group-hover:underline sm:text-3xl"
				>
					{trip.name}
				</h2>
				<p class="mt-1 text-sm {image ? 'text-white/90' : 'text-base-content/80'}">
					{dates(trip)}
				</p>
			</div>
		</a>

		<div class="p-4 sm:p-5">
			{#if phase.kind === 'active'}
				<div class="flex items-center justify-between gap-3">
					<h3 class="text-lg font-bold">{$t('dashboard.today')}</h3>
					<a {href} class="btn btn-primary btn-sm">
						{$t('dashboard.open_today')}
						<ChevronRight class="h-4 w-4" />
					</a>
				</div>
				{#if today.length > 0}
					<div class="mt-2 divide-y divide-base-300/60">
						{#each today as event (event.id)}<EventRow {event} />{/each}
					</div>
				{:else}
					<p class="mt-2 text-sm text-base-content/70">{$t('dashboard.nothing_today')}</p>
				{/if}
			{:else}
				<div class="flex flex-wrap items-center justify-between gap-3">
					<p class="text-sm text-base-content/70">
						{$t('cards.location_count', { values: { count: trip.location_count } })}
					</p>
					<div class="flex flex-wrap gap-2">
						{#if phase.kind === 'recent' && trip.type === 'trip'}
							<a href="/collections/{trip.id}?view=story" class="btn btn-outline btn-sm">
								{$t('collection.wrapup_view_story')}
							</a>
							<a {href} class="btn btn-primary btn-sm">{$t('dashboard.review_visits')}</a>
						{:else}
							<a {href} class="btn btn-primary btn-sm">
								{$t('dashboard.open_collection')}
								<ChevronRight class="h-4 w-4" />
							</a>
						{/if}
					</div>
				</div>
			{/if}
		</div>
	{:else if phase.kind === 'idle'}
		<div
			class="relative flex min-h-72 flex-col items-center justify-center bg-linear-to-b from-primary/5 to-primary/15 p-6 text-center"
		>
			<div class="relative">
				<div class="mx-auto w-fit rounded-2xl bg-base-100 p-3 shadow-sm">
					<CompassRose class="h-9 w-9 text-primary" />
				</div>
				<h2 id="dashboard-lead" class="mt-4 text-2xl font-bold">
					{$t('dashboard.where_next')}
				</h2>
				<p class="mt-1 max-w-sm text-balance text-base-content/70">
					{$t('dashboard.where_next_text')}
				</p>
				<a href="/collections?new=1" class="btn btn-primary mt-5">
					<Plus class="h-5 w-5" />
					{$t('collection.new_collection')}
				</a>
			</div>
		</div>
	{:else}
		<div class="relative bg-linear-to-b from-primary/5 to-primary/15 p-4 sm:p-6">
			<div class="relative">
				<h2 id="dashboard-lead" class="text-2xl font-bold">{$t('dashboard.first_steps')}</h2>
				<ul class="mt-4 grid gap-3 md:grid-cols-3">
					{#each steps as step (step.key)}
						<li>
							<a
								href={step.href}
								class="flex h-full items-center gap-4 rounded-box border border-base-300 bg-base-100 p-4 shadow-sm transition-shadow hover:shadow-md md:flex-col md:items-start"
							>
								<span class="rounded-xl bg-primary/10 p-2.5">
									<step.icon class="h-7 w-7 text-primary" />
								</span>
								<span>
									<span class="block font-semibold">{$t(`dashboard.step_${step.key}`)}</span>
									<span class="mt-0.5 block text-sm text-base-content/70">
										{$t(`dashboard.step_${step.key}_text`)}
									</span>
								</span>
							</a>
						</li>
					{/each}
				</ul>
			</div>
		</div>
	{/if}
</section>
