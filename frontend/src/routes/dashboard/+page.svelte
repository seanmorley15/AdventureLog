<script lang="ts">
	import { onMount } from 'svelte';
	import { locale, t } from 'svelte-i18n';
	import type { PageData } from './$types';
	import type { CalendarApiEvent } from '#lib/calendar/types.js';
	import { apiEventsToDisplayEvents } from '#lib/calendar/events.js';
	import CalendarAgenda from '#lib/components/calendar/CalendarAgenda.svelte';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import PhaseCard from '#lib/components/dashboard/PhaseCard.svelte';
	import Sky from '#lib/components/dashboard/Sky.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import PageHeader from '#lib/components/shared/PageHeader.svelte';
	import { dashboardPhase } from '#lib/dashboard.js';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { getLocalDateString } from '#lib/index.js';
	import AlertCircle from '~icons/mdi/alert-circle';
	import AirplaneTakeoff from '~icons/mdi/airplane-takeoff';
	import ChevronRight from '~icons/mdi/chevron-right';
	import City from '~icons/mdi/city-variant-outline';
	import Earth from '~icons/mdi/earth';
	import EmailAlert from '~icons/mdi/email-alert';
	import FolderPlus from '~icons/mdi/folder-plus-outline';
	import MapMarkerMultiple from '~icons/mdi/map-marker-multiple';
	import MapMarkerStar from '~icons/mdi/map-marker-star-outline';
	import Plus from '~icons/mdi/plus';
	import Moon from '~icons/mdi/weather-night';
	import Sun from '~icons/mdi/white-balance-sunny';
	import Sunrise from '~icons/mdi/weather-sunset-up';
	import Sunset from '~icons/mdi/weather-sunset';

	interface Props {
		data: PageData;
	}

	let { data }: Props = $props();

	const MAX_EVENTS = 5;

	const user = $derived(data.user);
	const stats = $derived(data.props.stats);
	const dateFormat = $derived(dateFormatFromUser(user));

	// svelte-ignore state_referenced_locally
	let hour = $state(data.props.hour);
	onMount(() => {
		hour = new Date().getHours();
	});
	const greeting = $derived.by(() => {
		if (hour >= 5 && hour < 12) return { part: 'morning', icon: Sunrise } as const;
		if (hour >= 12 && hour < 17) return { part: 'afternoon', icon: Sun } as const;
		if (hour >= 17 && hour < 22) return { part: 'evening', icon: Sunset } as const;
		return { part: 'night', icon: Moon } as const;
	});
	const greetingText = $derived($t(`dashboard.greeting_${greeting.part}`));
	const name = $derived(user?.first_name || user?.username);

	const phase = $derived(
		dashboardPhase({
			active: data.props.activeTrip,
			recent: data.props.recentTrip,
			upcoming: data.props.upcomingTrips[0] ?? null,
			locationCount: stats?.location_count ?? 0
		})
	);
	const leadTripId = $derived('trip' in phase ? phase.trip.id : null);
	const otherTrips = $derived(data.props.upcomingTrips.filter((trip) => trip.id !== leadTripId));

	const userTimezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const toDisplay = (events: CalendarApiEvent[]) =>
		apiEventsToDisplayEvents(
			events,
			'event',
			userTimezone,
			{ eventTimezone: $t('calendar.event timezone'), localTimezone: $t('calendar.your timezone') },
			dateFormat
		);
	const today = $derived(toDisplay(data.props.todayEvents));
	// The trips themselves are above, and so is today's plan.
	const agenda = $derived.by(() => {
		const shown = new Set(data.props.todayEvents.map((event) => event.id));
		const localToday = getLocalDateString(new Date());
		return toDisplay(data.props.upcomingEvents)
			.filter(
				(event) =>
					event.extendedProps.type !== 'collection' &&
					!shown.has(event.id) &&
					event.start.split('T')[0] >= localToday
			)
			.slice(0, MAX_EVENTS);
	});

	const numbers = $derived(
		stats
			? [
					{
						label: $t('adventures.countries'),
						value: stats.visited_country_count,
						total: stats.total_countries,
						icon: Earth,
						tone: 'bg-success/15 text-success',
						href: '/worldtravel'
					},
					{
						label: $t('adventures.regions'),
						value: stats.visited_region_count,
						icon: MapMarkerStar,
						tone: 'bg-info/15 text-info',
						href: '/worldtravel'
					},
					{
						label: $t('adventures.cities'),
						value: stats.visited_city_count,
						icon: City,
						tone: 'bg-warning/15 text-warning',
						href: '/worldtravel'
					},
					{
						label: $t('dashboard.locations_visited'),
						value: stats.visited_location_count,
						total: stats.location_count,
						icon: MapMarkerMultiple,
						tone: 'bg-primary/15 text-primary',
						href: '/locations'
					}
				]
			: []
	);
	const format = (value: number) => value.toLocaleString($locale ?? 'en');
</script>

<svelte:head>
	<meta name="description" content={$t('dashboard.page_description')} />
</svelte:head>

{#snippet sectionTitle(title: string, href?: string)}
	<div class="mb-3 flex items-center justify-between gap-3">
		<h2 class="text-lg font-bold">{title}</h2>
		{#if href}
			<a {href} class="btn btn-ghost btn-sm -mr-2">
				{$t('dashboard.view_all')}
				<ChevronRight class="h-4 w-4" />
			</a>
		{/if}
	</div>
{/snippet}

<div
	class="min-h-[calc(100dvh-var(--navbar-height))] bg-gradient-to-br from-base-200 via-base-100 to-base-200"
>
	<PageHeader
		title={name ? `${greetingText}, ${name}` : greetingText}
		tabTitle={$t('dashboard.page_title')}
		icon={greeting.icon}
		subtitle={stats?.visited_country_count
			? $t('dashboard.countries_explored', { values: { count: stats.visited_country_count } })
			: undefined}
	>
		{#snippet backdrop()}<Sky part={greeting.part} />{/snippet}
		{#snippet actions()}
			<a
				href="/collections?new=1"
				class="btn btn-outline btn-sm bg-base-100 max-sm:px-2.5"
				aria-label={$t('collection.new_collection')}
			>
				<FolderPlus class="h-5 w-5" />
				<span class="max-sm:hidden">{$t('collection.new_collection')}</span>
			</a>
			<a
				href="/locations?new=1"
				class="btn btn-primary btn-sm max-sm:px-2.5"
				aria-label={$t('dashboard.new_location')}
			>
				<Plus class="h-5 w-5" />
				<span class="max-sm:hidden">{$t('dashboard.new_location')}</span>
			</a>
		{/snippet}
	</PageHeader>

	<div class="mx-auto max-w-screen-2xl space-y-6 px-4 pt-4 pb-12 sm:px-6 sm:pt-6 lg:space-y-8">
		{#if data.props.loadError}
			<EmptyState icon={AlertCircle} failed title={$t('dashboard.stats_error')} />
		{:else}
			{#if data.props.inviteCount > 0}
				<a
					href="/collections?view=invites"
					class="alert alert-info alert-soft transition-shadow hover:shadow-md"
				>
					<EmailAlert class="h-5 w-5 shrink-0" />
					<span
						>{$t('dashboard.invites_waiting', {
							values: { count: data.props.inviteCount }
						})}</span
					>
				</a>
			{/if}

			<div
				class={[
					'grid grid-cols-1 items-start gap-6',
					otherTrips.length > 0 && 'lg:grid-rows-[auto_1fr]',
					agenda.length > 0 &&
						'lg:grid-cols-[minmax(0,1fr)_22rem] xl:grid-cols-[minmax(0,1fr)_26rem]'
				]}
			>
				<PhaseCard {phase} {today} {dateFormat} />

				{#if agenda.length > 0}
					<section
						class={[
							'rounded-box border border-base-300 bg-base-100 p-4 shadow-sm sm:p-5',
							otherTrips.length > 0 && 'lg:row-span-2'
						]}
					>
						{@render sectionTitle($t('calendar.upcoming_agenda'), '/calendar')}
						<CalendarAgenda events={agenda} linked />
					</section>
				{/if}

				{#if otherTrips.length > 0}
					<section>
						{@render sectionTitle($t('dashboard.coming_up'), '/collections')}
						<ul class={['grid gap-3', otherTrips.length > 1 && 'md:grid-cols-2']}>
							{#each otherTrips as trip (trip.id)}
								{@const image = trip.primary_image?.image ?? trip.location_images?.[0]?.image}
								<li>
									<a
										href="/collections/{trip.id}"
										class="flex items-center gap-4 rounded-box border border-base-300 bg-base-100 p-3 shadow-sm transition-shadow hover:shadow-md"
									>
										{#if image}
											<img
												src={image}
												alt=""
												loading="lazy"
												class="h-16 w-20 shrink-0 rounded-field object-cover"
											/>
										{:else}
											<span
												class="flex h-16 w-20 shrink-0 items-center justify-center rounded-field bg-primary/10"
											>
												<AirplaneTakeoff class="h-7 w-7 text-primary" />
											</span>
										{/if}
										<span class="min-w-0">
											<span class="line-clamp-2 font-semibold wrap-anywhere">{trip.name}</span>
											<span class="block text-sm text-base-content/70">
												{formatDisplayDate(trip.start_date, dateFormat, { timeZone: 'UTC' })}
												<span class="whitespace-nowrap">
													· {$t('cards.in_days', {
														values: { count: trip.days_until_start ?? 0 }
													})}
												</span>
											</span>
										</span>
									</a>
								</li>
							{/each}
						</ul>
					</section>
				{/if}
			</div>

			{#if stats && phase.kind !== 'new'}
				<section aria-label={$t('profile.travel_statistics')}>
					<ul
						class="grid grid-cols-2 gap-px overflow-hidden rounded-box border border-base-300 bg-base-300 shadow-sm lg:grid-cols-4"
					>
						{#each numbers as number (number.label)}
							<li>
								<a
									href={number.href}
									class="flex h-full items-center gap-3 bg-base-100 p-3 transition-colors hover:bg-base-200 sm:gap-4 sm:p-5"
								>
									<span class="shrink-0 rounded-xl p-2.5 sm:p-3 {number.tone}">
										<number.icon class="h-6 w-6 sm:h-7 sm:w-7" />
									</span>
									<span class="min-w-0">
										<span class="block text-2xl leading-tight font-bold sm:text-3xl">
											{format(number.value)}{#if number.total}<span
													class="text-sm font-normal text-base-content/70"
													>/{format(number.total)}</span
												>{/if}
										</span>
										<span class="block text-sm text-base-content/70">{number.label}</span>
									</span>
								</a>
							</li>
						{/each}
					</ul>
				</section>
			{/if}

			{#if data.props.recentLocations.length > 0}
				<section>
					{@render sectionTitle($t('dashboard.recently_updated'), '/locations')}
					<!-- On phones the cards sit side by side, so the page stays short. -->
					<div
						class="grid gap-4 max-md:-mx-4 max-md:snap-x max-md:scroll-px-4 max-md:auto-cols-[82%] max-md:grid-flow-col max-md:overflow-x-auto max-md:px-4 max-md:pb-3 md:grid-cols-2 md:gap-6 xl:grid-cols-3"
					>
						{#each data.props.recentLocations as adventure (adventure.id)}
							<div class="min-w-0 max-md:snap-start">
								<LocationCard {adventure} readOnly {user} />
							</div>
						{/each}
					</div>
				</section>
			{/if}
		{/if}
	</div>
</div>
