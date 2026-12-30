<script lang="ts">
	import { safeHref } from '#lib/html-sanitize.js';
	import { run } from 'svelte/legacy';

	import { createEventDispatcher } from 'svelte';
	import { t } from 'svelte-i18n';
	import { formatDistance } from '#lib';
	import { renderMarkdown } from '#lib/markdown.js';
	import { shownRating } from '#lib/rating.js';
	import CardRating from '#lib/components/cards/parts/CardRating.svelte';
	import type {
		Location,
		PlaceSearchResult,
		Recommendation,
		ContentImage,
		DuplicateLocationMatch
	} from '#lib/types.js';
	import DuplicateLocationPrompt from '#lib/components/locations/DuplicateLocationPrompt.svelte';
	import type { ImagePinProperties } from '#lib/map/imagePins.js';
	import { getImagePinNavigationUrl, getImagePinParentTypeKey } from '#lib/map/imagePins.js';
	import { providerLabel } from '#lib/map/places.js';
	import ImageDisplayModal from '#lib/components/ImageDisplayModal.svelte';
	import ImageFrame from '#lib/components/ImageFrame.svelte';
	import NearbyPhotos from '#lib/components/shared/NearbyPhotos.svelte';
	import PhotoCredits from '#lib/components/shared/PhotoCredits.svelte';
	import { placeContentImage } from '#lib/images.js';
	import { page } from '$app/state';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';

	import ArrowLeft from '~icons/mdi/arrow-left';
	import OpenInNew from '~icons/mdi/open-in-new';
	import Phone from '~icons/mdi/phone';
	import Web from '~icons/mdi/web';
	import Star from '~icons/mdi/star';
	import StarHalfFull from '~icons/mdi/star-half-full';
	import StarOutline from '~icons/mdi/star-outline';
	import ClockOutline from '~icons/mdi/clock-outline';
	import LightningIcon from '~icons/mdi/lightning-bolt';
	import Plus from '~icons/mdi/plus';
	import NoPhoto from '#lib/components/shared/NoPhoto.svelte';
	import { categoryMeta, type RecommendationCategory } from '#lib/recommendations/categories.js';
	import MapMarker from '~icons/mdi/map-marker';
	import LinkIcon from '~icons/mdi/link-variant';

	interface Props {
		selectionKind?: 'pin' | 'place' | 'recommendation' | 'image' | null;
		location?: Location | null;
		place?: PlaceSearchResult | null;
		recommendation?: Recommendation | null;
		imagePin?: ImagePinProperties | null;
		pinName?: string;
		pinVisitStatus?: 'visited' | 'planned' | null;
		pinCategoryIcon?: string;
		loading?: boolean;
		error?: string | null;
		isQuickAdding?: boolean;
		showLodgingAdd?: boolean;
		isMetric?: boolean;
		duplicateMatches?: DuplicateLocationMatch[];
		isCheckingDuplicates?: boolean;
		showDuplicatePrompt?: boolean;
		/** Sit inside another card instead of filling a map drawer. */
		embedded?: boolean;
		/** Embedded in a low sheet: the photos are one row and the buttons are small. */
		compact?: boolean;
		/** More is still being looked up about the place. */
		lookingUp?: boolean;
		/** Photos taken near a place without one of its own were picked for it. */
		onpickphotos?: (picked: Pick<Recommendation, 'photos' | 'photo_credits'>) => void;
		/** The surrounding modal already shows the name and address. */
		hideHeading?: boolean;
	}

	let {
		selectionKind = null,
		location = null,
		place = null,
		recommendation = null,
		imagePin = null,
		pinName = '',
		pinVisitStatus = null,
		pinCategoryIcon = '',
		loading = false,
		error = null,
		isQuickAdding = false,
		showLodgingAdd = false,
		isMetric = true,
		duplicateMatches = [],
		isCheckingDuplicates = false,
		showDuplicatePrompt = false,
		embedded = false,
		compact = false,
		lookingUp = false,
		onpickphotos,
		hideHeading = false
	}: Props = $props();

	const dateFormat = $derived(dateFormatFromUser(page.data?.user));

	const dispatch = createEventDispatcher<{
		back: void;
		viewFull: { pinId: string };
		viewImageParent: { href: string };
		quickAdd: void;
		addDetails: void;
		addLodging: void;
	}>();

	let photoModalOpen = $state(false);
	let selectedPhotos: ContentImage[] = $state([]);
	let selectedPhotoIndex = $state(0);
	let photoTitle = $state('');
	let photoSubtitle = $state('');
	let descriptionExpanded = $state(false);

	const DESCRIPTION_COLLAPSE_CHARS = 320;

	function formatDate(value: string | null | undefined): string {
		if (!value) return '';
		return formatDisplayDate(value, dateFormat);
	}

	function renderStars(rating: number | null | undefined) {
		if (rating === null || rating === undefined || Number.isNaN(rating)) return [];
		const stars = [];
		const fullStars = Math.floor(rating);
		const hasHalfStar = rating % 1 >= 0.5;
		for (let i = 0; i < 5; i++) {
			if (i < fullStars) stars.push({ type: 'full', key: i });
			else if (i === fullStars && hasHalfStar) stars.push({ type: 'half', key: i });
			else stars.push({ type: 'empty', key: i });
		}
		return stars;
	}

	// price_level is 0 (free) to 4 (very expensive).
	function getPriceLevelDisplay(priceLevel: number | null | undefined) {
		if (priceLevel == null || priceLevel < 1) return '';
		return '$'.repeat(Math.min(priceLevel, 4));
	}

	function distanceLabel(km: number | null | undefined, metric: boolean) {
		return km == null ? '' : formatDistance(metric ? 'metric' : 'imperial', km * 1000);
	}

	function openPhotoUrls(urls: string[], title: string, subtitle = '', startIndex = 0) {
		selectedPhotos = urls.map((url, index) =>
			placeContentImage(`photo-${index}`, url, index === 0, photoCredits)
		);
		photoTitle = title;
		photoSubtitle = subtitle;
		selectedPhotoIndex = startIndex;
		photoModalOpen = true;
	}

	function openLocationImages(
		images: ContentImage[],
		title: string,
		subtitle = '',
		startIndex = 0
	) {
		selectedPhotos = images;
		photoTitle = title;
		photoSubtitle = subtitle;
		selectedPhotoIndex = startIndex;
		photoModalOpen = true;
	}

	function hasValidRating(value: number | null | undefined): boolean {
		return value !== null && value !== undefined && !Number.isNaN(value);
	}

	function plainTextFromMarkdown(markdown: string): string {
		return markdown
			.replace(/```[\s\S]*?```/g, ' ')
			.replace(/`[^`]*`/g, ' ')
			.replace(/!\[[^\]]*]\([^)]*\)/g, ' ')
			.replace(/\[[^\]]*]\([^)]*\)/g, '$1')
			.replace(/[#>*_~\-]/g, ' ')
			.replace(/\s+/g, ' ')
			.trim();
	}

	let title = $derived(
		selectionKind === 'pin'
			? location?.name || pinName
			: selectionKind === 'place'
				? place?.name
				: selectionKind === 'recommendation'
					? recommendation?.name
					: selectionKind === 'image'
						? imagePin?.parentName || $t('images.map_pin_title')
						: ''
	);
	let subtitle = $derived(
		selectionKind === 'pin'
			? location?.location
			: selectionKind === 'place'
				? place?.location
				: selectionKind === 'recommendation'
					? recommendation?.address
					: selectionKind === 'image'
						? imagePin
							? $t(getImagePinParentTypeKey(imagePin.parentType))
							: ''
						: ''
	);
	let rating = $derived(
		selectionKind === 'pin'
			? location
				? shownRating(location)
				: null
			: selectionKind === 'place'
				? place?.rating
				: recommendation?.rating
	);
	let displayRating = $derived(hasValidRating(rating) ? (rating as number) : null);
	let externalPhotoUrls = $derived(
		selectionKind === 'place'
			? place?.photos || []
			: selectionKind === 'recommendation'
				? recommendation?.photos || []
				: []
	);
	const foundAt = $derived(
		selectionKind === 'place' && place
			? { lat: place.lat, lng: place.lng }
			: selectionKind === 'recommendation' && recommendation
				? { lat: recommendation.latitude, lng: recommendation.longitude }
				: null
	);
	let photoCredits = $derived(
		(selectionKind === 'place' ? place : recommendation)?.photo_credits ?? {}
	);
	let openingHours = $derived(
		selectionKind === 'place' || selectionKind === 'recommendation'
			? (selectionKind === 'place' ? place : recommendation)?.opening_hours
			: null
	);
	let locationImages = $derived(
		selectionKind === 'pin' && location?.images?.length ? location.images : []
	);
	const withoutPhoto = $derived(
		!loading &&
			selectionKind !== 'image' &&
			locationImages.length === 0 &&
			externalPhotoUrls.length === 0
	);
	const placeIcon = $derived(
		selectionKind === 'pin'
			? location?.category?.icon || pinCategoryIcon
			: selectionKind === 'recommendation' && recommendation
				? categoryMeta(recommendation.category as RecommendationCategory).emoji
				: MapMarker
	);
	let descriptionText = $derived(
		selectionKind === 'pin'
			? location?.description
			: selectionKind === 'place'
				? place?.description
				: selectionKind === 'recommendation'
					? recommendation?.description
					: null
	);
	let poweredBy = $derived(
		selectionKind === 'place'
			? providerLabel(place?.provider || place?.powered_by)
			: selectionKind === 'recommendation' && recommendation
				? recommendation.source === 'google'
					? 'Google Maps'
					: 'OpenStreetMap'
				: null
	);
	let selectionKey = $derived(
		selectionKind === 'pin'
			? (location?.id ?? pinName)
			: selectionKind === 'place'
				? (place?.place_id ?? place?.name)
				: selectionKind === 'recommendation'
					? recommendation?.id
					: selectionKind === 'image'
						? imagePin?.imageId
						: ''
	);
	let imageParentHref = $derived(imagePin ? getImagePinNavigationUrl(imagePin) : null);
	$effect(() => {
		selectionKey;
		descriptionExpanded = false;
	});
	let descriptionPlain = $derived(
		descriptionText?.trim() ? plainTextFromMarkdown(descriptionText) : ''
	);
	let descriptionIsLong = $derived(descriptionPlain.length > DESCRIPTION_COLLAPSE_CHARS);
	let descriptionPreview = $derived(
		descriptionIsLong
			? `${descriptionPlain.slice(0, DESCRIPTION_COLLAPSE_CHARS).trim()}…`
			: descriptionPlain
	);
</script>

{#if photoModalOpen}
	<ImageDisplayModal
		images={selectedPhotos}
		initialIndex={selectedPhotoIndex}
		name={photoTitle}
		location={photoSubtitle}
		on:close={() => (photoModalOpen = false)}
	/>
{/if}

<div
	class={embedded
		? 'flex h-full min-h-0 flex-1 flex-col'
		: 'flex h-full min-h-0 max-h-full flex-col'}
>
	{#if !embedded}
		<button
			type="button"
			class="btn btn-ghost btn-sm mb-4 shrink-0 justify-start gap-2"
			onclick={() => dispatch('back')}
		>
			<ArrowLeft class="w-4 h-4" />
			{$t('map.back_to_controls')}
		</button>
	{/if}

	{#if !selectionKind}
		<p class="text-sm text-base-content/70">{$t('map.select_on_map')}</p>
	{:else if loading && selectionKind === 'pin' && !location}
		<div class="space-y-3 flex-1">
			<div class="flex items-center gap-2">
				<span class="loading loading-spinner loading-sm"></span>
				<span class="text-sm text-base-content/70">{$t('map.loading_details')}</span>
			</div>
			<div class="skeleton h-6 w-3/4"></div>
			<div class="skeleton h-32 w-full"></div>
			<div class="skeleton h-24 w-full"></div>
		</div>
	{:else if error}
		<div role="alert" class="alert alert-error alert-soft">
			<span class="text-sm">{error}</span>
		</div>
	{:else}
		<div
			class={embedded
				? [
						'scrollbar-slim min-h-0 flex-1 overflow-y-auto px-4 md:px-6',
						compact ? 'space-y-3 pb-4' : 'space-y-4 py-4'
					]
				: 'scrollbar-slim -mx-6 min-h-0 flex-1 space-y-4 overflow-x-hidden overflow-y-auto px-6'}
		>
			{#if !hideHeading}
				<div class={['flex items-start gap-3', compact && 'pe-10']}>
					{#if withoutPhoto}
						<div class="h-14 w-14 shrink-0 overflow-hidden rounded-lg">
							<NoPhoto icon={placeIcon} name={title} small />
						</div>
					{/if}
					<div class="min-w-0 flex-1">
						<h2 class="text-lg font-bold leading-tight">{title}</h2>
						{#if subtitle}
							<p class="text-sm text-base-content/70 mt-1 leading-snug">{subtitle}</p>
						{/if}
					</div>
				</div>
			{/if}

			{#if compact && showDuplicatePrompt && (selectionKind === 'place' || selectionKind === 'recommendation')}
				<DuplicateLocationPrompt matches={duplicateMatches} checking={isCheckingDuplicates} />
			{/if}

			{#if selectionKind === 'image' && imagePin}
				<div class="rounded-xl overflow-hidden border border-base-300">
					<img
						src={imagePin.imageUrl}
						alt=""
						class="w-full max-h-64 object-cover bg-base-200"
						loading="lazy"
					/>
				</div>
				<div class="flex flex-wrap items-center gap-2">
					<div class="badge badge-error badge-sm badge-outline">
						{$t(getImagePinParentTypeKey(imagePin.parentType))}
					</div>
					{#if imagePin.isPrimary}
						<div class="badge badge-primary badge-sm">{$t('settings.primary')}</div>
					{/if}
				</div>
			{/if}

			{#if selectionKind === 'pin'}
				<div class="flex flex-wrap items-center gap-2">
					{#if pinVisitStatus}
						<div
							class="badge badge-sm {pinVisitStatus === 'visited' ? 'badge-success' : 'badge-info'}"
						>
							{pinVisitStatus === 'visited' ? $t('adventures.visited') : $t('adventures.planned')}
						</div>
					{/if}
					{#if pinCategoryIcon}
						<div class="badge badge-ghost badge-sm text-base">{pinCategoryIcon}</div>
					{/if}
					{#if location?.category?.display_name}
						<div class="badge badge-outline badge-sm">{location.category.display_name}</div>
					{/if}
					{#if location?.user && page.data?.user && location.user.uuid !== page.data.user.uuid}
						<div class="badge badge-ghost badge-sm">
							{$t('cards.with_owner', {
								values: { name: location.user.first_name || location.user.username }
							})}
						</div>
					{/if}
				</div>
			{/if}

			{#if displayRating !== null}
				<div class="flex items-center gap-2">
					<div class="flex items-center text-warning">
						{#each renderStars(displayRating) as star (star.key)}
							{#if star.type === 'full'}
								<Star class="w-4 h-4" />
							{:else if star.type === 'half'}
								<StarHalfFull class="w-4 h-4" />
							{:else}
								<StarOutline class="w-4 h-4" />
							{/if}
						{/each}
					</div>
					<span class="text-sm font-medium">{displayRating}</span>
					{#if selectionKind === 'place' && place?.review_count}
						<span class="text-xs text-base-content/70">({place.review_count.toLocaleString()})</span
						>
					{/if}
					{#if selectionKind === 'recommendation' && recommendation?.review_count}
						<span class="text-xs text-base-content/70"
							>({recommendation.review_count.toLocaleString()})</span
						>
					{/if}
				</div>
			{/if}

			{#if selectionKind === 'recommendation' && recommendation}
				<div class="flex flex-wrap gap-2">
					{#if recommendation.primary_type}
						<div class="badge badge-ghost badge-sm">{recommendation.primary_type}</div>
					{/if}
					{#if recommendation.distance_km != null}
						<div class="badge badge-ghost badge-sm">
							<MapMarker class="w-3 h-3" />
							{distanceLabel(recommendation.distance_km, isMetric)}
						</div>
					{/if}
					{#if recommendation.price_level}
						<div class="badge badge-ghost badge-sm">
							{getPriceLevelDisplay(recommendation.price_level)}
						</div>
					{/if}
					{#if recommendation.is_open_now === true}
						<div class="badge badge-success badge-sm">{$t('map.open_now')}</div>
					{:else if recommendation.is_open_now === false}
						<div class="badge badge-ghost badge-sm">{$t('map.closed_now')}</div>
					{/if}
				</div>
			{/if}

			{#if selectionKind === 'pin' && locationImages.length > 0}
				<div>
					{#if !compact}
						<h3 class="text-sm font-semibold mb-2">{$t('adventures.images')}</h3>
					{/if}
					<div
						class={compact
							? 'flex gap-2 overflow-x-auto [scrollbar-width:none]'
							: 'grid grid-cols-2 gap-2'}
					>
						{#each locationImages as image, i}
							<button
								type="button"
								class={[
									'relative aspect-square overflow-hidden rounded-lg border border-base-300 ring-primary ring-inset hover:ring-2',
									compact ? 'w-24 shrink-0' : 'w-full'
								]}
								onclick={() => openLocationImages(locationImages, title || '', subtitle || '', i)}
							>
								<ImageFrame source={image.source} className="w-full h-full">
									<img src={image.image} alt="" class="w-full h-full object-cover" />
									{#snippet overlays()}
										<div>
											{#if image.is_primary}
												<span class="badge badge-primary badge-xs absolute top-1 end-1"
													>{$t('settings.primary')}</span
												>
											{/if}
										</div>
									{/snippet}
								</ImageFrame>
							</button>
						{/each}
					</div>
				</div>
			{:else if externalPhotoUrls.length > 0}
				<div>
					{#if !compact}
						<h3 class="text-sm font-semibold mb-2">{$t('adventures.images')}</h3>
					{/if}
					<div
						class={compact
							? 'flex gap-2 overflow-x-auto [scrollbar-width:none]'
							: 'grid grid-cols-2 gap-2'}
					>
						{#each externalPhotoUrls.slice(0, 6) as photo, i}
							<button
								type="button"
								class={[
									'aspect-square overflow-hidden rounded-lg border border-base-300 ring-primary ring-inset hover:ring-2',
									compact ? 'w-24 shrink-0' : 'w-full'
								]}
								onclick={() => openPhotoUrls(externalPhotoUrls, title || '', subtitle || '', i)}
							>
								<ImageFrame className="w-full h-full">
									<img src={photo} alt="" class="w-full h-full object-cover" />
								</ImageFrame>
							</button>
						{/each}
					</div>
					<PhotoCredits
						credits={externalPhotoUrls.slice(0, 6).map((url) => photoCredits[url])}
						class="mt-1.5"
					/>
				</div>
			{/if}

			{#if foundAt && onpickphotos}
				<NearbyPhotos
					{...foundAt}
					photos={externalPhotoUrls}
					wait={lookingUp}
					onpick={onpickphotos}
				/>
			{/if}

			{#if selectionKind === 'pin' && location}
				<div class="flex flex-wrap gap-2 text-xs">
					<div class="badge badge-ghost badge-sm">
						{$t('map.visits')}: {location.visits?.length ?? 0}
					</div>
					{#if location.trails?.length}
						<div class="badge badge-ghost badge-sm">
							{$t('adventures.trails')}: {location.trails.length}
						</div>
					{/if}
					{#if location.attachments?.length}
						<div class="badge badge-ghost badge-sm">
							{$t('adventures.attachments')}: {location.attachments.length}
						</div>
					{/if}
				</div>

				{#if location.visits?.length}
					<div>
						<h3 class="text-sm font-semibold mb-2">{$t('adventures.visits')}</h3>
						<ul class="space-y-2">
							{#each location.visits.slice(0, 5) as visit}
								<li
									class="flex items-center justify-between gap-2 text-xs text-base-content/70 bg-base-200/60 rounded-lg px-3 py-2"
								>
									<span>
										{#if visit.start_date}
											{formatDate(visit.start_date)}
											{#if formatDate(visit.end_date) && formatDate(visit.end_date) !== formatDate(visit.start_date)}
												– {formatDate(visit.end_date)}
											{/if}
										{:else}
											{$t('adventures.visit')}
										{/if}
									</span>
									{#if visit.rating != null}
										<CardRating rating={visit.rating} />
									{/if}
								</li>
							{/each}
							{#if location.visits.length > 5}
								<li class="text-xs text-base-content/70">
									+{location.visits.length - 5} more
								</li>
							{/if}
						</ul>
					</div>
				{/if}

				{#if location.link}
					<a
						href={safeHref(location.link)}
						target="_blank"
						rel="noopener noreferrer"
						class="btn btn-ghost btn-sm gap-2 justify-start w-full"
					>
						<LinkIcon class="w-4 h-4" />
						<span class="truncate">{$t('map.visit_website')}</span>
						<OpenInNew class="w-3 h-3 shrink-0" />
					</a>
				{/if}
			{/if}

			{#if descriptionText?.trim()}
				<div>
					<h3 class="text-sm font-semibold mb-2">{$t('adventures.description')}</h3>
					{#if descriptionExpanded}
						<article class="prose prose-sm max-w-none text-base-content">
							{@html renderMarkdown(descriptionText)}
						</article>
					{:else if descriptionIsLong}
						<p class="text-sm text-base-content/70 leading-relaxed whitespace-pre-wrap">
							{descriptionPreview}
						</p>
					{:else}
						<article class="prose prose-sm max-w-none text-base-content">
							{@html renderMarkdown(descriptionText)}
						</article>
					{/if}
					{#if descriptionIsLong}
						<button
							type="button"
							class="btn btn-ghost btn-xs mt-2 px-0"
							onclick={() => (descriptionExpanded = !descriptionExpanded)}
						>
							{descriptionExpanded ? $t('map.show_less') : $t('map.show_more')}
						</button>
					{/if}
				</div>
			{/if}

			{#if selectionKind === 'pin' && location?.tags?.length}
				<div>
					<h3 class="text-sm font-semibold mb-2">{$t('adventures.tags')}</h3>
					<div class="flex flex-wrap gap-1">
						{#each location.tags as tag}
							<span class="badge badge-ghost badge-sm">{tag}</span>
						{/each}
					</div>
				</div>
			{/if}

			{#if openingHours?.length}
				<div class="text-xs space-y-1">
					<div class="font-semibold flex items-center gap-1">
						<ClockOutline class="w-4 h-4" />
						{$t('map.hours')}
					</div>
					{#each openingHours as hour}
						<p class="text-base-content/70">{hour}</p>
					{/each}
				</div>
			{/if}

			{#if selectionKind === 'place' && place}
				{#if place.phone_number}
					<a href="tel:{place.phone_number}" class="btn btn-ghost btn-sm gap-2 justify-start">
						<Phone class="w-4 h-4" />
						{place.phone_number}
					</a>
				{/if}
				{#if place.website || place.google_maps_url}
					<a
						href={place.website || place.google_maps_url}
						target="_blank"
						rel="noopener noreferrer"
						class="btn btn-ghost btn-sm gap-2 justify-start"
					>
						<Web class="w-4 h-4" />
						{$t('map.visit_website')}
						<OpenInNew class="w-3 h-3" />
					</a>
				{/if}
			{/if}

			{#if selectionKind === 'recommendation' && recommendation}
				{#if recommendation.phone_number}
					<a
						href="tel:{recommendation.phone_number}"
						class="btn btn-ghost btn-sm gap-2 justify-start"
					>
						<Phone class="w-4 h-4" />
						{recommendation.phone_number}
					</a>
				{/if}
				{#if recommendation.website || recommendation.google_maps_url}
					<a
						href={recommendation.website || recommendation.google_maps_url}
						target="_blank"
						rel="noopener noreferrer"
						class="btn btn-ghost btn-sm gap-2 justify-start"
					>
						<Web class="w-4 h-4" />
						{$t('map.visit_website')}
						<OpenInNew class="w-3 h-3" />
					</a>
				{/if}
			{/if}

			{#if poweredBy}
				<p class="text-xs text-base-content/70">
					{$t('map.powered_by', { values: { provider: poweredBy } })}
				</p>
			{/if}
		</div>

		<div
			class={embedded
				? [
						'flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-base-300 px-4 md:px-6',
						compact
							? 'py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] [&>.btn]:h-auto [&>.btn]:min-h-10 [&>.btn]:flex-1 [&>.btn]:px-2 [&>.btn>svg]:hidden'
							: 'py-3'
					]
				: 'mt-4 shrink-0 space-y-2 border-t border-base-300 pt-4'}
		>
			{#if selectionKind === 'pin' && location?.id}
				<button
					type="button"
					class="btn btn-primary w-full"
					onclick={() => dispatch('viewFull', { pinId: location.id })}
				>
					{$t('map.view_details')}
				</button>
			{/if}

			{#if selectionKind === 'image' && imageParentHref}
				<button
					type="button"
					class="btn btn-primary w-full"
					onclick={() => dispatch('viewImageParent', { href: imageParentHref })}
				>
					{$t('adventures.open_details')}
				</button>
			{/if}

			{#if selectionKind === 'place' || selectionKind === 'recommendation'}
				{#if showDuplicatePrompt && !compact}
					<DuplicateLocationPrompt matches={duplicateMatches} checking={isCheckingDuplicates} />
				{/if}
				{#if embedded && showLodgingAdd && selectionKind === 'recommendation'}
					<button type="button" class="btn btn-ghost gap-2" onclick={() => dispatch('addLodging')}>
						{$t('map.add_as_lodging')}
					</button>
				{/if}
				{#if embedded}
					<button
						type="button"
						class="btn btn-outline gap-2"
						disabled={isQuickAdding}
						onclick={() => dispatch('addDetails')}
					>
						<Plus class="w-4 h-4" />
						{$t('map.add_with_details')}
					</button>
				{/if}
				<button
					type="button"
					class="btn btn-primary gap-2 {embedded ? '' : 'w-full'}"
					aria-busy={isQuickAdding}
					onclick={() => !isQuickAdding && dispatch('quickAdd')}
				>
					{#if isQuickAdding}
						<span class="loading loading-spinner h-4 w-4"></span>
					{:else}
						<LightningIcon class="w-4 h-4" />
					{/if}
					{$t('map.quick_add')}
				</button>
				{#if !embedded}
					<button
						type="button"
						class="btn btn-outline w-full gap-2"
						disabled={isQuickAdding}
						onclick={() => dispatch('addDetails')}
					>
						<Plus class="w-4 h-4" />
						{$t('map.add_with_details')}
					</button>
					{#if showLodgingAdd && selectionKind === 'recommendation'}
						<button
							type="button"
							class="btn btn-ghost w-full gap-2"
							onclick={() => dispatch('addLodging')}
						>
							{$t('map.add_as_lodging')}
						</button>
					{/if}
				{/if}
			{/if}
		</div>
	{/if}
</div>
