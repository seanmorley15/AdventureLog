<script lang="ts">
	import { createEventDispatcher, onMount } from 'svelte';
	import type { Collection, Lodging, User } from '#lib/types.js';
	import { addToast } from '#lib/toasts.js';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import Bed from '~icons/mdi/bed';
	import LodgingQuickStart from './LodgingQuickStart.svelte';
	import LodgingDetails from './LodgingDetails.svelte';
	import MediaStep from '../shared/MediaStep.svelte';
	import DiscardConfirm from '../shared/DiscardConfirm.svelte';
	import { inferLodgingTypeFromPlace } from '#lib/utils/lodgingType.js';

	const dispatch = createEventDispatcher();

	// Store the initial visit date internally so it persists even if parent clears it
	let storedInitialVisitDate: string | null = $state(null);

	let modal: HTMLDialogElement;
	let details: ReturnType<typeof LodgingDetails> | null = $state(null);
	let discard: ReturnType<typeof DiscardConfirm> | null = $state(null);
	let confirmingDiscard = $state(false);
	let googleMapsEnabled = $state(false);
	let isEditMode = $state(false);
	let pendingGooglePhotoUrls: string[] = $state([]);

	// Whether a save/create occurred during this modal session
	let didSave = $state(false);

	let steps = $state([
		{
			name: $t('adventures.quick_start'),
			selected: true,
			requires_id: false
		},
		{
			name: $t('adventures.details'),
			selected: false,
			requires_id: false
		},
		{
			name: $t('settings.media'),
			selected: false,
			requires_id: true
		}
	]);

	// Details stays mounted, hidden, on Media, so unsaved edits are there on coming back and still
	// count when closing. Quick Start starts the form over.
	let keepDetails = $state(false);

	function setStep(stepIndex: number) {
		if (stepIndex === 1) keepDetails = true;
		else if (stepIndex === 0) keepDetails = false;
		steps = steps.map((step, index) => ({
			...step,
			selected: index === stepIndex
		}));
	}

	function handleStepSelect(stepIndex: number) {
		if (stepIndex === 0 && isEditMode) {
			return;
		}
		if (steps[stepIndex]?.requires_id && !lodging?.id) {
			return;
		}
		setStep(stepIndex);
	}

	function handleDetailsBack() {
		if (isEditMode) {
			requestClose();
			return;
		}
		setStep(0);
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

		pendingGooglePhotoUrls = Array.isArray(prefill.photos)
			? prefill.photos.filter((url: unknown) => typeof url === 'string' && url.trim()).slice(0, 5)
			: [];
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

	interface Props {
		user?: User | null;
		collection?: Collection | null;
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
		itineraryDayLabel?: string | null;
		lodging?: Lodging | null;
		lodgingToEdit?: Lodging | null;
	}

	let {
		user = null,
		collection = null,
		initialVisitDate = null,
		itineraryDayLabel = null,
		lodging = $bindable(null),
		lodgingToEdit = null
	}: Props = $props();

	$effect.pre(() => {
		if (initialVisitDate && !storedInitialVisitDate) {
			storedInitialVisitDate = initialVisitDate;
		}
	});

	// Track which lodging we're currently editing to prevent unnecessary overwrites
	let previousLodgingId: string | null = $state(null);

	// Reactively update internal state when switching between edit/new.
	// This prevents stale values when the parent reuses `bind:lodging`.
	// Only runs when actually switching to a different lodging, not on every reactive update.
	$effect.pre(() => {
		const currentLodgingId = lodgingToEdit?.id ?? null;

		if (currentLodgingId !== previousLodgingId) {
			previousLodgingId = currentLodgingId;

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
			} else if (!lodging?.id) {
				// Only reset to empty if we don't already have a saved lodging with an ID
				lodging = createEmptyLodging();
				storedInitialVisitDate = initialVisitDate;
				// Reset steps for a fresh lodging creation session
				steps = [
					{ name: $t('adventures.quick_start'), selected: true, requires_id: false },
					{ name: $t('adventures.details'), selected: false, requires_id: false },
					{ name: $t('settings.media'), selected: false, requires_id: true }
				];
			}
		}
	});

	onMount(async () => {
		modal = document.getElementById('my_modal_1') as HTMLDialogElement;
		modal.showModal();
		isEditMode = Boolean(lodgingToEdit?.id);

		if (isEditMode) {
			setStep(1);
		} else {
			setStep(0);
		}

		void loadIntegrations();
	});

	function handleDetailsSave(e: CustomEvent) {
		void handleDetailsSaveAsync(e);
	}

	async function handleDetailsSaveAsync(e: CustomEvent) {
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
			setStep(1);
			return;
		}

		setStep(2);
	}

	function close() {
		// If a save occurred, notify the parent with appropriate event
		if (didSave && lodging) {
			if (lodgingToEdit) {
				dispatch('save', lodging);
			} else {
				dispatch('create', lodging);
			}
		}

		dispatch('close');
	}

	// Escape, X and Done ask first when the Details step has unsaved edits.
	function requestClose() {
		void discard?.requestClose();
	}
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<dialog
	id="my_modal_1"
	class="modal modal-bottom md:modal-middle backdrop-blur-xs"
	oncancel={(event) => discard?.handleCancel(event)}
>
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
	<div
		class="modal-box lodging-modal-box relative w-11/12 max-w-6xl bg-gradient-to-br from-base-100 via-base-100 to-base-200 border border-base-300 shadow-2xl flex flex-col p-0 overflow-hidden rounded-none md:rounded-2xl"
		role="dialog"
		onkeydown={(event) => discard?.handleKeydown(event)}
		tabindex="0"
	>
		<!-- Header Section - Following adventurelog pattern -->
		<div
			class="shrink-0 bg-base-100/90 backdrop-blur-lg border-b border-base-300 px-4 md:px-6 py-3 md:py-4"
			inert={confirmingDiscard}
		>
			<div class="flex items-center justify-between gap-3">
				<div class="flex items-center gap-3 min-w-0">
					<div class="p-2 bg-primary/10 rounded-xl">
						<Bed class="w-6 h-6 text-primary" />
					</div>
					<div>
						<h1 class="text-3xl font-bold text-primary bg-clip-text">
							{lodgingToEdit ? $t('lodging.edit_lodging') : $t('lodging.new_lodging')}
						</h1>
						<p class="text-sm text-base-content/80">
							{lodgingToEdit
								? $t('lodging.update_lodging_details')
								: $t('lodging.create_new_lodging')}
						</p>
					</div>
				</div>

				<ul
					class="timeline timeline-vertical timeline-compact sm:timeline-horizontal sm:timeline-normal"
				>
					{#each steps as step, index}
						<li>
							{#if index > 0}
								<hr class="bg-base-300" />
							{/if}
							<div class="timeline-middle">
								<svg
									xmlns="http://www.w3.org/2000/svg"
									viewBox="0 0 20 20"
									fill="currentColor"
									class="h-4 w-4 sm:h-5 sm:w-5 {step.selected
										? 'text-primary'
										: 'text-base-content/70'}"
								>
									<path
										fill-rule="evenodd"
										d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.857-9.809a.75.75 0 00-1.214-.882l-3.483 4.79-1.88-1.88a.75.75 0 10-1.06 1.061l2.5 2.5a.75.75 0 001.137-0.089l4-5-5z"
										clip-rule="evenodd"
									/>
								</svg>
							</div>
							<button
								class="timeline-end timeline-box text-xs sm:text-sm px-2 py-1 sm:px-3 sm:py-2 {step.selected
									? 'bg-primary text-primary-content'
									: 'bg-base-200'} {step.requires_id && !lodging?.id
									? 'opacity-50 cursor-not-allowed'
									: ''} {index === 0 && isEditMode
									? 'opacity-50 cursor-not-allowed'
									: 'hover:bg-primary/80 cursor-pointer'} transition-colors"
								onclick={() => handleStepSelect(index)}
								disabled={(step.requires_id && !lodging?.id) || (index === 0 && isEditMode)}
							>
								<span class="hidden sm:inline">{step.name}</span>
								<span class="sm:hidden"
									>{step.name.substring(0, 8)}{step.name.length > 8 ? '...' : ''}</span
								>
							</button>
							{#if index < steps.length - 1}
								<hr class="bg-base-300" />
							{/if}
						</li>
					{/each}
				</ul>

				<!-- Close Button -->
				<button
					type="button"
					class="btn btn-ghost btn-square shrink-0"
					aria-label={$t('about.close')}
					title={$t('about.close')}
					onclick={requestClose}
				>
					<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M6 18L18 6M6 6l12 12"
						/>
					</svg>
				</button>
			</div>
		</div>

		<div
			class="flex-1 min-h-0 overflow-hidden [&>*]:h-full [&>*]:min-h-0"
			inert={confirmingDiscard}
		>
			{#if steps[0].selected && !isEditMode}
				<LodgingQuickStart
					googleEnabled={googleMapsEnabled}
					collectionId={collection?.id || null}
					itineraryDate={storedInitialVisitDate}
					itineraryLabel={itineraryDayLabel}
					basemapType={normalizeBasemapType(user?.map_style)}
					on:addDetails={(e) => {
						applyQuickStartPrefill(e.detail.prefill);
						setStep(1);
					}}
					on:manual={() => {
						setStep(1);
					}}
					on:quickAdded={(e) => {
						lodging = e.detail.location;
						pendingGooglePhotoUrls = [];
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
						pendingGooglePhotoUrls = [];
						didSave = true;
						setStep(1);
					}}
					on:quickAddedDone={(e) => {
						lodging = e.detail.location;
						pendingGooglePhotoUrls = [];
						didSave = true;
						close();
					}}
					on:cancel={() => close()}
				/>
			{/if}
			{#if keepDetails}
				<div class:hidden={!steps[1].selected}>
					<LodgingDetails
						bind:this={details}
						currentUser={user}
						initialLodging={lodging}
						{collection}
						bind:editingLodging={lodging}
						on:back={handleDetailsBack}
						on:save={handleDetailsSave}
						initialVisitDate={storedInitialVisitDate}
					/>
				</div>
			{/if}
			{#if steps[2].selected && lodging}
				<MediaStep
					bind:images={lodging.images}
					bind:attachments={lodging.attachments}
					bind:pendingGooglePhotoUrls
					itemName={lodging.name}
					on:back={() => {
						setStep(1);
					}}
					on:close={requestClose}
					itemId={lodging.id}
					contentType="lodging"
				/>
			{/if}
		</div>

		<DiscardConfirm
			bind:this={discard}
			bind:open={confirmingDiscard}
			isDirty={() => details?.isDirty() ?? false}
			onClose={close}
		/>
	</div>
</dialog>

<style>
	.lodging-modal-box {
		width: 100%;
		max-width: 100%;
		height: 100dvh;
		max-height: 100dvh;
	}

	@media (min-width: 768px) {
		.lodging-modal-box {
			width: min(96vw, 72rem);
			max-width: 72rem;
			height: min(90dvh, 56rem);
			max-height: 90dvh;
		}
	}
</style>
