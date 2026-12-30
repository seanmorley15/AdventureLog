<script lang="ts">
	import { createEventDispatcher, onMount, untrack } from 'svelte';
	import type { Collection, Lodging, User } from '#lib/types.js';
	import { addToast } from '#lib/toasts.js';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { extractPlacePhotoUrls, tripPoints } from '#lib/map/places.js';
	import Bed from '~icons/mdi/bed';
	import FormIcon from '~icons/mdi/text-box-edit-outline';
	import ImageIcon from '~icons/mdi/image-multiple';
	import LodgingQuickStart from './LodgingQuickStart.svelte';
	import LodgingDetails from './LodgingDetails.svelte';
	import AppDialog from '../shared/AppDialog.svelte';
	import MediaStep from '../shared/MediaStep.svelte';
	import EditorSteps from '../shared/EditorSteps.svelte';
	import Tabs from '../shared/Tabs.svelte';
	import { inferLodgingTypeFromPlace } from '#lib/utils/lodgingType.js';

	const dispatch = createEventDispatcher();

	interface Props {
		user?: User | null;
		collection?: Collection | null;
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
		itineraryDayLabel?: string | null;
		lodging?: Lodging | null;
		lodgingToEdit?: Lodging | null;
		/** Open a specific step when editing. */
		initialStep?: 'media' | null;
	}

	let {
		user = null,
		collection = null,
		initialVisitDate = null,
		itineraryDayLabel = null,
		lodging = $bindable(null),
		lodgingToEdit = null,
		initialStep = null
	}: Props = $props();

	let dialog: AppDialog | null = $state(null);
	let details: LodgingDetails | null = $state(null);
	let googleMapsEnabled = $state(false);
	let pendingPlacePhotoUrls: string[] = $state([]);

	// Fixed for as long as the editor is open, also when the parent clears its own.
	const visitDate = untrack(() => initialVisitDate);
	// A stay that exists shows its parts as tabs. A new one goes through them as steps, past the
	// place when it came with one (a recommendation).
	const isEditMode = untrack(() => Boolean(lodgingToEdit?.id));
	const editedName = untrack(() => lodgingToEdit?.name ?? '');
	type Step = 'place' | 'details' | 'media';
	let step: Step = $state(untrack(() => initialStep ?? (lodgingToEdit ? 'details' : 'place')));

	// Details stays mounted, hidden, on Media, so unsaved edits are there on coming back and still
	// count when closing. The place step starts the form over.
	let keepDetails = $state(untrack(() => step === 'details'));

	function setStep(next: Step) {
		if (next === 'details') keepDetails = true;
		else if (next === 'place') keepDetails = false;
		step = next;
	}

	const stepNames = $derived({
		place: $t('place_search.step'),
		details: $t('adventures.details'),
		media: $t('detail.photos_and_files')
	});

	// The map opens on the trip: its locations, and where else you sleep.
	const near = untrack(() => tripPoints(collection));

	// Whether something was saved while the editor was open, so the parent hears of it on closing.
	let didSave = $state(false);

	// Photos and files save as they are added: they count too.
	function mediaIds() {
		return [...(lodging?.images ?? []), ...(lodging?.attachments ?? [])]
			.map((item) => item.id)
			.join();
	}

	function resolveLodging(): Lodging {
		if (lodging == null) {
			lodging = createEmptyLodging();
		}
		return lodging;
	}

	function applyQuickStartPrefill(prefill: any) {
		if (!prefill) return;

		const current = resolveLodging();
		if (prefill.name) current.name = prefill.name;
		if (prefill.location) current.location = prefill.location;
		if (typeof prefill.latitude === 'number') current.latitude = prefill.latitude;
		if (typeof prefill.longitude === 'number') current.longitude = prefill.longitude;
		if (typeof prefill.rating === 'number') current.rating = prefill.rating;
		if (!current.link && (prefill.website || prefill.google_maps_url)) {
			current.link = prefill.website || prefill.google_maps_url;
		}
		if (!current.description && prefill.description) {
			current.description = prefill.description;
		}

		if (!current.type) {
			current.type = inferLodgingTypeFromPlace(prefill.type, prefill.types);
		}

		pendingPlacePhotoUrls = extractPlacePhotoUrls(prefill.photos);
	}

	async function loadIntegrations() {
		try {
			const res = await fetch('/api/integrations/');
			if (!res.ok) return;
			const integrations = await res.json();
			googleMapsEnabled = Boolean(integrations?.google_maps);
		} catch {
			googleMapsEnabled = false;
		}
	}

	function createEmptyLodging(): Lodging {
		return {
			id: '',
			user: '',
			name: '',
			type: '',
			description: null,
			rating: null,
			link: null,
			check_in: null,
			check_out: null,
			timezone: null,
			reservation_number: null,
			price: null,
			price_currency: 'USD',
			latitude: null,
			longitude: null,
			location: null,
			is_public: false,
			collection: null,
			collection_name: null,
			created_at: '',
			updated_at: '',
			images: [],
			attachments: []
		};
	}

	// The editor works on a copy of the stay it was opened with.
	$effect.pre(() => {
		untrack(() => {
			if (lodgingToEdit) {
				lodging = {
					id: lodgingToEdit.id || '',
					user: lodgingToEdit.user || '',
					name: lodgingToEdit.name || '',
					type: lodgingToEdit.type || '',
					description: lodgingToEdit.description || null,
					rating: lodgingToEdit.rating || null,
					link: lodgingToEdit.link || null,
					check_in: lodgingToEdit.check_in || null,
					check_out: lodgingToEdit.check_out || null,
					timezone: lodgingToEdit.timezone || null,
					reservation_number: lodgingToEdit.reservation_number || null,
					price: lodgingToEdit.price || null,
					price_currency: lodgingToEdit.price_currency || 'USD',
					latitude: lodgingToEdit.latitude || null,
					longitude: lodgingToEdit.longitude || null,
					location: lodgingToEdit.location || null,
					is_public: lodgingToEdit.is_public || false,
					collection: lodgingToEdit.collection || null,
					collection_name: lodgingToEdit.collection_name ?? null,
					created_at: lodgingToEdit.created_at || '',
					updated_at: lodgingToEdit.updated_at || '',
					images: lodgingToEdit.images || [],
					attachments: lodgingToEdit.attachments || []
				};
			} else {
				lodging = createEmptyLodging();
			}
		});
	});

	let openedMedia = '';
	onMount(() => {
		openedMedia = mediaIds();
		void loadIntegrations();
	});

	function handleDetailsSave(e: CustomEvent) {
		// Update the entire lodging object with all saved data
		const detail = e.detail || {};
		const base = resolveLodging();
		const previousImages = base.images || [];
		const previousAttachments = base.attachments || [];
		const savedLodging: Lodging = { ...base, ...detail };
		// Preserve any prefilled 'rec-' images or attachments if the server returned an empty array
		if (Array.isArray(detail.images)) {
			if (
				detail.images.length === 0 &&
				previousImages.some((i) => String(i.id).startsWith('rec-'))
			) {
				savedLodging.images = previousImages;
			}
		} else {
			savedLodging.images = previousImages;
		}
		if (Array.isArray(detail.attachments)) {
			if (
				detail.attachments.length === 0 &&
				previousAttachments.some((a) => String(a.id).startsWith('rec-'))
			) {
				savedLodging.attachments = previousAttachments;
			}
		} else {
			savedLodging.attachments = previousAttachments;
		}

		lodging = savedLodging;

		// Mark that a save occurred so close() will notify parent
		didSave = true;

		// Only allow moving to Media once we have a persisted id.
		if (!savedLodging.id) {
			addToast('error', $t('adventures.lodging_save_error'));
			return;
		}

		if (isEditMode) close();
		else setStep('media');
	}

	function close() {
		if (lodging?.id && (didSave || mediaIds() !== openedMedia)) {
			dispatch(lodgingToEdit ? 'save' : 'create', lodging);
		}
		dispatch('close');
	}

	// Escape, X and Done ask first when the details have unsaved edits.
	function requestClose() {
		dialog?.requestClose();
	}
</script>

{#snippet tabs()}
	<Tabs
		tabs={[
			{ id: 'details', label: stepNames.details, icon: FormIcon },
			{
				id: 'media',
				label: stepNames.media,
				icon: ImageIcon,
				count: (lodging?.images?.length ?? 0) + (lodging?.attachments?.length ?? 0)
			}
		]}
		value={step}
		label={$t('lodging.edit_lodging')}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

{#snippet progress()}
	<EditorSteps
		steps={[
			// Once it is saved there is nothing left to find.
			{ id: 'place', label: stepNames.place, disabled: Boolean(lodging?.id) },
			{ id: 'details', label: stepNames.details },
			{ id: 'media', label: stepNames.media, disabled: !lodging?.id }
		]}
		value={step}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

<AppDialog
	bind:this={dialog}
	size="lg"
	steps
	icon={Bed}
	title={isEditMode ? $t('lodging.edit_lodging') : $t('lodging.new_lodging')}
	subtitle={isEditMode ? editedName : undefined}
	isDirty={() => details?.isDirty() ?? false}
	onClose={close}
	toolbar={isEditMode ? tabs : progress}
>
	{#if step === 'place'}
		<LodgingQuickStart
			googleEnabled={googleMapsEnabled}
			collectionId={collection?.id || null}
			itineraryDate={visitDate}
			{near}
			itineraryLabel={itineraryDayLabel}
			basemapType={normalizeBasemapType(user?.map_style)}
			on:addDetails={(e) => {
				applyQuickStartPrefill(e.detail.prefill);
				setStep('details');
			}}
			on:manual={() => setStep('details')}
			on:quickAdded={(e) => {
				lodging = e.detail.location;
				pendingPlacePhotoUrls = [];
				didSave = true;
				dispatch('quickAddCreated', {
					location: e.detail.location,
					itineraryItem: e.detail.itineraryItem || null,
					itineraryDate: e.detail.itineraryDate || null
				});
				close();
			}}
			on:quickAddedEdit={(e) => {
				lodging = e.detail.location;
				pendingPlacePhotoUrls = [];
				didSave = true;
				setStep('details');
			}}
			on:quickAddedDone={(e) => {
				lodging = e.detail.location;
				pendingPlacePhotoUrls = [];
				didSave = true;
				close();
			}}
			on:cancel={requestClose}
		/>
	{/if}
	{#if keepDetails}
		<div class={step === 'details' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
			<LodgingDetails
				bind:this={details}
				currentUser={user}
				initialLodging={lodging}
				{collection}
				isNew={!isEditMode}
				{near}
				bind:editingLodging={lodging}
				on:back={() => (isEditMode || lodging?.id ? requestClose() : setStep('place'))}
				on:save={handleDetailsSave}
				initialVisitDate={visitDate}
			/>
		</div>
	{/if}
	{#if step === 'media' && lodging}
		<MediaStep
			bind:images={lodging.images}
			bind:attachments={lodging.attachments}
			bind:pendingPlacePhotoUrls
			itemName={lodging.name}
			showBack={!isEditMode}
			on:back={() => setStep('details')}
			on:close={requestClose}
			itemId={lodging.id}
			contentType="lodging"
		/>
	{/if}
</AppDialog>
