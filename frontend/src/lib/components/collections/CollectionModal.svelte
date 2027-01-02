<script lang="ts">
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { apiErrorCode, apiErrorMessage } from '#lib/api/index.js';
	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import MarkdownEditor from '../MarkdownEditor.svelte';
	import { addToast } from '#lib/toasts.js';
	import type { Collection, ContentImage, SlimCollection } from '#lib/types.js';
	import DateInput from '../shared/DateInput.svelte';
	import { addDays } from '#lib/collections/plan.js';
	import { defaultTimezone, inclusiveDayCount } from '#lib/dateUtils.js';
	import TimezoneSelector from '../TimezoneSelector.svelte';
	import CollectionShareSheet from './CollectionShareSheet.svelte';
	import DeleteWarning from '../DeleteWarning.svelte';
	import { formSnapshot } from '#lib/form-draft.js';
	import { normalizeLink } from '#lib/location-save.js';

	// Icons
	import CollectionIcon from '~icons/mdi/folder-multiple';
	import CalendarIcon from '~icons/mdi/calendar';
	import LinkIcon from '~icons/mdi/link';
	import TripIcon from '~icons/mdi/airplane-takeoff';
	import FolderIcon from '~icons/mdi/folder-outline';
	import ChevronDown from '~icons/mdi/chevron-down';
	import ShareIcon from '~icons/mdi/share-variant';
	import CloseIcon from '~icons/mdi/close';
	import ImageIcon from '~icons/mdi/image-multiple';

	const dispatch = createEventDispatcher();

	interface Props {
		collectionToEdit?: Collection | SlimCollection | null;
	}

	let { collectionToEdit = null }: Props = $props();

	let collection: Collection = $state({
		id: '',
		name: '',
		description: '',
		start_date: null,
		end_date: null,
		type: 'folder',
		user: '',
		is_public: false,
		locations: [],
		link: '',
		shared_with: [],
		itinerary: [],
		status: null,
		days_until_start: null,
		primary_image: null,
		primary_image_id: null,
		itinerary_days: []
	});

	let coverImageId: string | null = $state(null);
	let showCoverGrid = $state(false);

	onMount(() => {
		const frame = requestAnimationFrame(() => {
			showCoverGrid = true;
		});
		return () => cancelAnimationFrame(frame);
	});
	const uid = $props.id();
	let planMode = $state<'dates' | 'days'>('dates');
	let dayCount = $state<number | null>(null);
	// Where the trip happens. New visits, stays and journeys in it start in this zone (#653, #801).
	let tripTimezone = $state(defaultTimezone(null));
	// A trip saved with no zone (Q24) keeps none until a zone is picked here; the picker only shows
	// this browser's zone as a suggestion.
	const zonelessTrip = $derived(collectionToEdit?.type === 'trip' && !collectionToEdit?.timezone);
	let tripTimezonePicked = $state(false);
	let isSaving = $state(false);
	let linkError = $state('');
	let linkInput: HTMLInputElement | undefined = $state();
	// What the form held on opening.
	let untouched = '';
	// A collection just made with "Save & share": the form gives way to its share sheet (#967).
	let sharing = $state<Collection | null>(null);

	// A day-based trip is edited by day count; a date-keyed trip keeps its dates until "Plan by days".
	const editingDayPlan = $derived(Boolean(collectionToEdit?.day_count));
	const canChoosePlanMode = $derived(!editingDayPlan && collectionToEdit?.type !== 'trip');
	const convertingFolder = $derived(
		collectionToEdit?.type === 'folder' && collection.type === 'trip'
	);
	const convertingToFolder = $derived(
		collectionToEdit?.type === 'trip' && collection.type === 'folder'
	);
	const usesDayCount = $derived(collection.type === 'trip' && planMode === 'days');
	const derivedEndDate = $derived(
		usesDayCount && collection.start_date && dayCount && dayCount > 0
			? addDays(collection.start_date, dayCount - 1)
			: null
	);
	// A folder needs no dates. One that has some keeps showing them, so they can be taken off.
	const showDates = $derived(
		collection.type === 'trip' ||
			(collectionToEdit?.type === 'folder' &&
				Boolean(collectionToEdit.start_date || collectionToEdit.end_date))
	);
	const datesRequired = $derived(collection.type === 'trip' && !usesDayCount && !convertingFolder);
	const types = [
		{
			value: 'trip',
			label: 'adventures.trip',
			hint: 'adventures.trip_type_hint',
			icon: TripIcon
		},
		{
			value: 'folder',
			label: 'adventures.folder',
			hint: 'adventures.folder_type_hint',
			icon: FolderIcon
		}
	] as const;
	let dateError = $state<{ field: 'start' | 'end'; key: string } | null>(null);
	let moreOpen = $state(false);

	function failDate(field: 'start' | 'end', key: string) {
		dateError = { field, key };
		// Only the field: its calendar opens on a click.
		document.getElementById(`${field}_date`)?.focus();
	}

	/** A trip planned by days ends when its days run out, so another end is another number of days. */
	function setEnd(end: string | null) {
		if (!end || !collection.start_date) return;
		if (end < collection.start_date) return failDate('end', 'collection.end_before_start');
		dateError = null;
		dayCount = inclusiveDayCount(collection.start_date, end);
	}
	let availableImages = $derived(coverCandidates(collectionToEdit));
	let previousCollectionId: string | null | undefined = undefined;

	function coverCandidates(source: Collection | SlimCollection | null): ContentImage[] {
		if (!source) return [];

		const pooled: ContentImage[] = [];
		if ('locations' in source && source.locations?.length) {
			for (const loc of source.locations) {
				// Only a location's own photos: a visit's photo is not the trip's to publish as its cover.
				if (loc.images?.length) pooled.push(...loc.images.filter((img) => !img.visit));
			}
		}
		if (pooled.length === 0 && 'location_images' in source && source.location_images?.length) {
			pooled.push(...source.location_images);
		}

		const deduped: ContentImage[] = [];
		for (const img of pooled) {
			if (!img?.id || !img.image || deduped.some((existing) => existing.id === img.id)) continue;
			deduped.push(img);
		}

		deduped.sort((a, b) => {
			if (a.is_primary && !b.is_primary) return -1;
			if (!a.is_primary && b.is_primary) return 1;
			return a.id.localeCompare(b.id);
		});
		return deduped;
	}

	$effect.pre(() => {
		const sourceId = collectionToEdit?.id ?? null;
		if (sourceId === previousCollectionId) return;

		previousCollectionId = sourceId;
		const locations =
			collectionToEdit && 'locations' in collectionToEdit ? collectionToEdit.locations || [] : [];
		const carriedCoverId =
			collectionToEdit?.primary_image?.id ??
			(collectionToEdit && 'primary_image_id' in collectionToEdit
				? (collectionToEdit.primary_image_id ?? null)
				: null);
		collection = {
			id: collectionToEdit?.id || '',
			name: collectionToEdit?.name || '',
			description: collectionToEdit?.description || '',
			start_date: collectionToEdit?.start_date || null,
			end_date: collectionToEdit?.end_date || null,
			type:
				collectionToEdit?.type ||
				(collectionToEdit
					? collectionToEdit.start_date && collectionToEdit.end_date
						? 'trip'
						: 'folder'
					: 'trip'),
			user: collectionToEdit?.user || '',
			is_public: collectionToEdit?.is_public || false,
			locations,
			link: collectionToEdit?.link || '',
			shared_with: collectionToEdit?.shared_with || [],
			itinerary:
				collectionToEdit && 'itinerary' in collectionToEdit ? collectionToEdit.itinerary || [] : [],
			status: collectionToEdit?.status ?? null,
			days_until_start: collectionToEdit?.days_until_start ?? null,
			primary_image: collectionToEdit?.primary_image ?? null,
			primary_image_id: carriedCoverId,
			itinerary_days: []
		};
		coverImageId = collection.primary_image?.id || collection.primary_image_id || null;
		dayCount = collectionToEdit?.day_count ?? null;
		planMode = collectionToEdit?.day_count ? 'days' : 'dates';
		tripTimezone = defaultTimezone(collectionToEdit);
		tripTimezonePicked = false;
		moreOpen = Boolean(collection.description || collection.link);
		dateError = null;
		untouched = untrack(() => formSnapshot(draftFields()));
	});

	function draftFields() {
		return {
			name: collection.name,
			description: collection.description,
			link: collection.link,
			type: collection.type,
			start_date: collection.start_date,
			end_date: collection.end_date,
			planMode,
			dayCount,
			tripTimezone,
			coverImageId
		};
	}

	function selectCover(imageId: string | null) {
		coverImageId = imageId;
		collection.primary_image_id = imageId;
	}

	function toSlimCollection(col: Collection): SlimCollection {
		return {
			id: col.id,
			user: col.user,
			name: col.name,
			description: col.description,
			is_public: col.is_public,
			start_date: col.start_date,
			end_date: col.end_date,
			type: col.type,
			timezone: col.timezone,
			day_count: col.day_count ?? null,
			is_archived: col.is_archived ?? false,
			link: col.link ?? null,
			created_at: col.created_at ?? '',
			updated_at: col.updated_at ?? '',
			location_images: (() => {
				const fromLocations = (col.locations || []).flatMap((loc) =>
					(loc.images || []).filter((img) => !img.visit)
				);
				return fromLocations.length > 0 ? fromLocations : availableImages;
			})(),
			location_count: col.location_count ?? (col.locations || []).length,
			shared_with: col.shared_with || [],
			status: col.status ?? null,
			days_until_start: col.days_until_start ?? null,
			primary_image: col.primary_image ?? null
		};
	}

	function close() {
		dispatch('close');
	}

	// Turning a trip into a folder waits for the in-app confirm; this holds the submit meanwhile.
	let pendingSubmit: Event | null = null;
	let confirmFolderOpen = $state(false);
	let folderConfirmed = false;

	function confirmTripToFolder() {
		const event = pendingSubmit;
		pendingSubmit = null;
		if (!event) return;
		folderConfirmed = true;
		void handleSubmit(event).finally(() => (folderConfirmed = false));
	}

	async function handleSubmit(event: Event) {
		event.preventDefault();
		if (isSaving) return;
		const shareAfterCreate =
			(event as SubmitEvent).submitter?.getAttribute('data-intent') === 'share';

		if (!collection.start_date) {
			collection.start_date = null;
		}
		if (!collection.end_date) {
			collection.end_date = null;
		}
		dateError = null;

		if (convertingToFolder && !folderConfirmed) {
			pendingSubmit = event;
			confirmFolderOpen = true;
			return;
		}

		const dayCountOptional = convertingFolder && !collectionToEdit?.day_count;
		if (usesDayCount && !dayCountOptional) {
			if (!dayCount || dayCount < 1) {
				addToast('error', $t('collection.day_count_required'));
				return;
			}
		} else if (usesDayCount && dayCount && dayCount < 1) {
			addToast('error', $t('collection.day_count_required'));
			return;
		} else if (
			collection.type === 'trip' &&
			!usesDayCount &&
			!convertingFolder &&
			(!collection.start_date || !collection.end_date)
		) {
			if (!collection.start_date) failDate('start', 'collection.start_date_missing');
			else failDate('end', 'collection.end_date_missing');
			return;
		}

		if (
			!usesDayCount &&
			collection.start_date &&
			collection.end_date &&
			collection.start_date > collection.end_date
		) {
			failDate('end', 'collection.end_before_start');
			return;
		}

		const payload: any = {
			name: collection.name,
			description: collection.description,
			// Dates typed before a new collection became a folder are not on screen, so not saved.
			start_date: collection.id || showDates ? collection.start_date : null,
			type: collection.type,
			link: collection.link,
			primary_image_id: coverImageId
		};
		if (usesDayCount && dayCount) {
			payload.day_count = dayCount;
		} else if (!usesDayCount) {
			payload.end_date = collection.id || showDates ? collection.end_date : null;
		}
		if (collection.type === 'trip' && (!zonelessTrip || tripTimezonePicked)) {
			payload.timezone = tripTimezone;
		}

		try {
			payload.link = normalizeLink(collection.link ?? '');
		} catch {
			linkError = $t('adventures.invalid_link');
			moreOpen = true;
			await tick();
			linkInput?.focus();
			return;
		}

		isSaving = true;
		try {
			if (collection.id === '') {
				let res = await fetch('/api/collections', {
					method: 'POST',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify(payload)
				});
				let data = await res.json();
				if (data.id) {
					collection = data as Collection;
					coverImageId = collection.primary_image?.id ?? null;
					collection.primary_image_id = coverImageId;
					addToast('success', $t('collection.collection_created'));
					if (shareAfterCreate) {
						sharing = collection;
					} else {
						dispatch('save', toSlimCollection(collection));
					}
				} else {
					console.error(data);
					addToast('error', apiErrorMessage(data, $t('collection.error_creating_collection')));
				}
			} else {
				let res = await fetch(`/api/collections/${collection.id}?locations=false`, {
					method: 'PATCH',
					headers: {
						'Content-Type': 'application/json'
					},
					body: JSON.stringify(payload)
				});
				let data = await res.json();
				if (data.id) {
					collection = data as Collection;
					coverImageId = collection.primary_image?.id ?? null;
					collection.primary_image_id = coverImageId;
					addToast('success', $t('collection.collection_edit_success'));
					dispatch('save', toSlimCollection(collection));
				} else {
					addToast(
						'error',
						apiErrorCode(data) === 'destination_required'
							? $t('collection.shorten_has_stops')
							: apiErrorMessage(data, $t('collection.error_editing_collection'))
					);
				}
			}
		} catch {
			addToast('error', $t('adventures.save_offline'));
		} finally {
			isSaving = false;
		}
	}

	/** The share sheet closed: hand the new collection (with any invites) to the page. */
	function finishSharing() {
		if (sharing) dispatch('save', toSlimCollection(sharing));
	}
</script>

{#snippet dateProblem(field: 'start' | 'end')}
	{#if dateError?.field === field}
		<p id="{uid}-date-error" class="mt-1 text-sm text-error" role="alert">{$t(dateError.key)}</p>
	{/if}
{/snippet}

{#if sharing}
	<CollectionShareSheet bind:collection={sharing} initialTab="people" onClose={finishSharing} />
{:else}
	<AppDialog
		icon={CollectionIcon}
		title={collectionToEdit ? $t('adventures.edit_collection') : $t('collection.new_collection')}
		subtitle={collectionToEdit?.name}
		busy={isSaving}
		isDirty={() => formSnapshot(draftFields()) !== untouched}
		onClose={close}
	>
		<form id="{uid}-form" method="post" onsubmit={handleSubmit} class="space-y-6">
			<section class="space-y-5">
				<!-- Name Field -->
				<div class="flex flex-col">
					<label class="field-label" for="name">
						{$t('adventures.name')}<span class="text-error ms-1">*</span>
					</label>
					<input
						type="text"
						id="name"
						name="name"
						bind:value={collection.name}
						class="input w-full"
						placeholder={$t('collection.enter_collection_name')}
						required
					/>
				</div>

				<div class="flex flex-col gap-2">
					<span class="field-label" id="collection-type-label"
						>{$t('adventures.collection_type')}</span
					>
					<div
						class="grid gap-3 sm:grid-cols-2"
						role="group"
						aria-labelledby="collection-type-label"
					>
						{#each types as type (type.value)}
							{@const chosen = collection.type === type.value}
							<button
								type="button"
								class={[
									'flex items-start gap-3 rounded-box border p-3 text-start transition-colors',
									chosen
										? 'border-primary bg-primary/10 ring-1 ring-primary'
										: 'border-base-300 bg-base-100 hover:border-primary/50'
								]}
								aria-pressed={chosen}
								onclick={() => {
									collection.type = type.value;
									dateError = null;
								}}
							>
								<span class="rounded-lg bg-primary/10 p-2 text-primary"
									><type.icon class="h-5 w-5" /></span
								>
								<span class="min-w-0">
									<span class="block font-semibold">{$t(type.label)}</span>
									<span class="block text-sm text-base-content/70">{$t(type.hint)}</span>
								</span>
							</button>
						{/each}
					</div>
					{#if convertingToFolder}
						<div class="alert alert-warning py-2 text-sm">
							{$t('collection.convert_to_folder_warning')}
						</div>
					{/if}
					{#if convertingFolder && !collectionToEdit?.day_count}
						<p class="field-hint">{$t('collection.folder_to_trip_hint')}</p>
					{/if}
				</div>

				{#if collection.type === 'trip' && canChoosePlanMode}
					<div class="flex flex-col gap-2">
						<span class="field-label" id="plan-mode-label">{$t('collection.plan_by')}</span>
						<div class="join w-full" role="radiogroup" aria-labelledby="plan-mode-label">
							<button
								type="button"
								class="btn btn-sm join-item flex-1 {planMode === 'dates' ? 'btn-primary' : ''}"
								aria-pressed={planMode === 'dates'}
								onclick={() => (planMode = 'dates')}
							>
								{$t('collection.plan_by_dates')}
							</button>
							<button
								type="button"
								class="btn btn-sm join-item flex-1 {planMode === 'days' ? 'btn-primary' : ''}"
								aria-pressed={planMode === 'days'}
								onclick={() => (planMode = 'days')}
							>
								{$t('collection.plan_by_day_count')}
							</button>
						</div>
					</div>
				{/if}

				{#if showDates}
					<div>
						<div class="grid items-start gap-4 sm:grid-cols-2">
							<div class="min-w-0">
								<label class="field-label" for="start_date">
									{usesDayCount ? $t('itinerary.start_date_optional') : $t('adventures.start_date')}
									{#if datesRequired}<span class="text-error">*</span>{/if}
								</label>
								<DateInput
									id="start_date"
									name="start_date"
									bind:value={collection.start_date}
									error={dateError?.field === 'start'}
									describedby={dateError?.field === 'start' ? `${uid}-date-error` : undefined}
									onchange={() => (dateError = null)}
								/>
								{@render dateProblem('start')}
							</div>
							{#if !usesDayCount}
								<div class="min-w-0">
									<label class="field-label" for="end_date">
										{$t('adventures.end_date')}
										{#if datesRequired}<span class="text-error">*</span>{/if}
									</label>
									<DateInput
										id="end_date"
										name="end_date"
										bind:value={collection.end_date}
										defaultView={collection.start_date}
										error={dateError?.field === 'end'}
										describedby={dateError?.field === 'end' ? `${uid}-date-error` : undefined}
										onchange={() => (dateError = null)}
									/>
									{@render dateProblem('end')}
								</div>
							{:else if collection.start_date}
								<div class="min-w-0">
									<label class="field-label" for="end_date">{$t('adventures.end_date')}</label>
									<DateInput
										id="end_date"
										bind:value={() => derivedEndDate, setEnd}
										clearable={false}
										defaultView={collection.start_date}
										error={dateError?.field === 'end'}
										describedby={dateError?.field === 'end' ? `${uid}-date-error` : undefined}
									/>
									{@render dateProblem('end')}
								</div>
							{/if}
						</div>
					</div>
				{/if}

				{#if usesDayCount}
					<div class="flex flex-col">
						<label class="field-label" for="day_count">
							{$t('collection.day_count')}
							{#if !(convertingFolder && !collectionToEdit?.day_count)}
								<span class="text-error ms-1">*</span>
							{/if}
						</label>
						<input
							type="number"
							id="day_count"
							name="day_count"
							class="input w-full"
							min="1"
							bind:value={dayCount}
							required={!(convertingFolder && !collectionToEdit?.day_count)}
						/>
						{#if !collection.start_date}
							<p class="field-hint">
								{$t('collection.day_count_hint')}
							</p>
						{/if}
					</div>
				{/if}
			</section>

			<!-- Date Warning Alert -->
			{#if editingDayPlan && collection.start_date !== (collectionToEdit?.start_date ?? null)}
				<div role="alert" class="alert alert-info">
					<CalendarIcon class="h-6 w-6 shrink-0" />
					<span>{$t('collection.day_plan_date_hint')}</span>
				</div>
			{:else if !editingDayPlan && collection.id && collectionToEdit?.start_date && collectionToEdit?.end_date && (collection.start_date !== collectionToEdit.start_date || collection.end_date !== collectionToEdit.end_date)}
				<div role="alert" class="alert alert-warning">
					<svg
						xmlns="http://www.w3.org/2000/svg"
						class="stroke-current shrink-0 h-6 w-6"
						fill="none"
						viewBox="0 0 24 24"
					>
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
						/>
					</svg>
					<div>
						<div class="font-bold">{$t('collection.changing_date_title')}</div>
						<div class="text-sm">
							{$t('collection.changing_date_warning')}
						</div>
					</div>
				</div>
			{/if}

			<details class="group rounded-box border border-base-300 bg-base-100" bind:open={moreOpen}>
				<summary
					class="flex cursor-pointer list-none items-center gap-3 rounded-box p-4 [&::-webkit-details-marker]:hidden"
				>
					<span class="min-w-0 flex-1">
						<span class="block font-semibold">{$t('collection.more_options')}</span>
						<span class="block truncate text-sm text-base-content/70">
							{[
								$t('adventures.description'),
								$t('adventures.link'),
								collection.type === 'trip' &&
									(zonelessTrip && !tripTimezonePicked
										? $t('collection.trip_timezone')
										: `${$t('collection.trip_timezone')}: ${tripTimezone}`)
							]
								.filter(Boolean)
								.join(', ')}
						</span>
					</span>
					<ChevronDown class="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" />
				</summary>
				<div class="space-y-4 px-4 pb-4">
					<!-- Description Field -->
					<div class="flex flex-col">
						<label class="field-label" for="description">{$t('adventures.description')}</label>
						<MarkdownEditor
							id="description"
							label={$t('adventures.description')}
							bind:text={collection.description}
							editor_height="h-32"
						/>
					</div>

					<!-- Link Field -->
					<div class="flex flex-col">
						<label class="field-label flex items-center gap-2" for="link">
							<LinkIcon class="w-4 h-4" />
							{$t('adventures.link')}
						</label>
						<input
							type="text"
							id="link"
							name="link"
							bind:this={linkInput}
							bind:value={collection.link}
							oninput={() => (linkError = '')}
							class="input w-full"
							class:input-error={linkError}
							placeholder="https://example.com"
							aria-invalid={linkError ? 'true' : undefined}
							aria-describedby={linkError ? 'link-error' : undefined}
						/>
						{#if linkError}
							<p id="link-error" class="mt-1 text-sm text-error" role="alert">
								{linkError}
							</p>
						{/if}
					</div>
					{#if collection.type === 'trip'}
						<div class="flex flex-col">
							<TimezoneSelector
								bind:selectedTimezone={tripTimezone}
								label={$t('collection.trip_timezone')}
								onselect={() => (tripTimezonePicked = true)}
							/>
							<p class="field-hint">
								{zonelessTrip && !tripTimezonePicked
									? $t('collection.trip_timezone_unset')
									: $t('collection.trip_timezone_hint')}
							</p>
						</div>
					{/if}
				</div>
			</details>

			<!-- Cover Image Selection -->
			{#if collection.id}
				<section>
					<div class="space-y-4">
						<div class="flex items-center gap-3">
							<div class="p-2 bg-primary/10 rounded-lg">
								<ImageIcon class="w-5 h-5 text-primary" />
							</div>
							<div>
								<h3 class="text-lg font-semibold">
									{$t('collection.cover_image') ?? 'Cover image'}
								</h3>
								<p class="text-sm text-base-content/70">
									{$t('collection.cover_image_hint') ??
										'Choose a cover from images in this collection.'}
								</p>
							</div>
						</div>

						{#if availableImages.length === 0}
							<div class="alert alert-info shadow-xs">
								<span>
									{$t('collection.no_images_available') ??
										'No images available from linked locations yet.'}
								</span>
							</div>
						{:else if !showCoverGrid}
							<div class="h-32 rounded-xl bg-base-200/60"></div>
						{:else}
							<div
								class="grid max-h-80 grid-cols-2 gap-3 overflow-y-auto sm:grid-cols-3 lg:grid-cols-4"
							>
								{#each availableImages as image (image.id)}
									<button
										type="button"
										class="relative group rounded-xl overflow-hidden border border-base-300 bg-base-200/30 hover:border-primary transition shadow-xs {coverImageId ===
										image.id
											? 'ring-2 ring-primary ring-offset-2 ring-offset-base-100'
											: ''}"
										onclick={() => selectCover(image.id)}
										aria-pressed={coverImageId === image.id}
									>
										<img
											src={image.image}
											alt=""
											loading="lazy"
											decoding="async"
											class="h-24 w-full object-cover"
										/>
										<div
											class="absolute inset-0 bg-gradient-to-t from-base-300/60 to-transparent opacity-0 group-hover:opacity-100 transition"
										></div>
										{#if coverImageId === image.id}
											<div class="absolute top-2 start-2 badge badge-primary gap-2 shadow-sm">
												{$t('collection.cover') ?? 'Cover'}
											</div>
										{:else if image.is_primary}
											<div class="absolute top-2 start-2 badge badge-ghost shadow-sm">
												{$t('collection.location_primary') ?? 'Location cover'}
											</div>
										{/if}
										<div
											class="absolute bottom-2 end-2 btn btn-xs btn-ghost bg-base-100/90 shadow-sm"
										>
											{coverImageId === image.id
												? ($t('collection.cover') ?? 'Cover')
												: ($t('collection.set_cover') ?? 'Set cover')}
										</div>
									</button>
								{/each}
							</div>
							<div class="flex justify-end">
								<button
									type="button"
									class="btn btn-ghost btn-sm"
									onclick={() => selectCover(null)}
								>
									<CloseIcon class="w-4 h-4" />
									<span>{$t('collection.clear_cover') ?? 'Clear cover'}</span>
								</button>
							</div>
						{/if}
					</div>
				</section>
			{/if}
		</form>
		{#snippet footer({ close })}
			<button type="button" class="btn btn-outline" disabled={isSaving} onclick={close}
				>{$t('adventures.cancel')}</button
			>
			{#if !collection.id}
				<button
					type="submit"
					form="{uid}-form"
					data-intent="share"
					class="btn btn-outline btn-primary"
					disabled={isSaving || !collection.name.trim()}
				>
					<ShareIcon class="h-5 w-5" />
					{$t('collection.save_and_share')}
				</button>
			{/if}
			<button
				type="submit"
				form="{uid}-form"
				class="btn btn-primary"
				disabled={isSaving || !collection.name.trim()}
			>
				{#if isSaving}<span class="loading loading-spinner loading-sm"></span>{/if}
				{$t('notes.save')}
			</button>
		{/snippet}
	</AppDialog>
{/if}

{#if confirmFolderOpen}
	<DeleteWarning
		title={$t('collection.trip_to_folder_title')}
		button_text={$t('collection.trip_to_folder_button')}
		description={$t('collection.trip_to_folder_confirm')}
		is_warning={false}
		on:close={() => (confirmFolderOpen = false)}
		on:confirm={confirmTripToFolder}
	/>
{/if}
