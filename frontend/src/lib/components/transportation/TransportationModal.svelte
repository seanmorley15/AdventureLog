<script lang="ts" module>
	import type { Transportation as TransportationType } from '#lib/types.js';

	export function createEmptyTransportation(): TransportationType {
		return {
			id: '',
			user: '',
			name: '',
			type: '',
			description: null,
			rating: null,
			link: null,
			date: null,
			end_date: null,
			start_timezone: null,
			end_timezone: null,
			flight_number: null,
			from_location: null,
			to_location: null,
			origin_latitude: null,
			origin_longitude: null,
			destination_latitude: null,
			destination_longitude: null,
			start_code: null,
			end_code: null,
			is_public: false,
			distance: null,
			price: null,
			price_currency: 'USD',
			collection: null,
			collection_name: null,
			created_at: '',
			updated_at: '',
			images: [],
			attachments: []
		};
	}
</script>

<script lang="ts">
	import { createEventDispatcher, onMount, tick, untrack } from 'svelte';
	import type { Collection, Transportation, User } from '#lib/types.js';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { tripPoints } from '#lib/map/places.js';
	import { emptyEnd, savedEnd, type Route } from '#lib/transportation.js';
	import { getTransportationTypeIcon } from '#lib/typeIcons.js';
	import FormIcon from '~icons/mdi/text-box-edit-outline';
	import ImageIcon from '~icons/mdi/image-multiple';
	import AppDialog from '../shared/AppDialog.svelte';
	import EditorSteps from '../shared/EditorSteps.svelte';
	import MediaStep from '../shared/MediaStep.svelte';
	import Tabs from '../shared/Tabs.svelte';
	import RouteStep from './RouteStep.svelte';
	import TransportationDetails from './TransportationDetails.svelte';

	const dispatch = createEventDispatcher();

	interface Props {
		user?: User | null;
		collection?: Collection | null;
		initialVisitDate?: string | null; // Used to pre-fill visit date when adding from itinerary planner
		transportation?: Transportation;
		transportationToEdit?: Transportation | null;
		/** Open a specific step when editing. */
		initialStep?: 'media' | null;
	}

	let {
		user = null,
		collection = null,
		initialVisitDate = null,
		transportation = $bindable(),
		transportationToEdit = null,
		initialStep = null
	}: Props = $props();

	// The editor works on a copy of the journey it was opened with.
	const edited = untrack(() => $state.snapshot(transportationToEdit) as Transportation | null);
	const isEditMode = Boolean(edited?.id);
	let current: Transportation = $state({ ...createEmptyTransportation(), ...edited });
	$effect.pre(() => {
		transportation = current;
	});

	// Shared by the first step and the details, so nothing entered is lost between them.
	let route: Route = $state(
		edited
			? {
					type: edited.type || '',
					from: savedEnd(
						edited.from_location,
						edited.start_code,
						edited.origin_latitude,
						edited.origin_longitude
					),
					to: savedEnd(
						edited.to_location,
						edited.end_code,
						edited.destination_latitude,
						edited.destination_longitude
					)
				}
			: { type: '', from: emptyEnd(), to: emptyEnd() }
	);

	// Fixed for as long as the editor is open, also when the parent clears its own.
	const visitDate = untrack(() => initialVisitDate);
	const basemapType = $derived(normalizeBasemapType(user?.map_style));
	// The map opens on the trip.
	const near = untrack(() => tripPoints(collection));

	let dialog: AppDialog | null = $state(null);
	let details: TransportationDetails | null = $state(null);
	type Step = 'route' | 'details' | 'media';
	let step: Step = $state(untrack(() => initialStep ?? (isEditMode ? 'details' : 'route')));
	// Once opened, the details stay mounted, hidden: unsaved edits are there on coming back.
	let keepDetails = $state(untrack(() => step === 'details'));
	let quickAdding = $state(false);

	function setStep(next: Step) {
		if (next === 'details') keepDetails = true;
		step = next;
	}

	const stepNames = $derived({
		route: $t('transportation.route'),
		details: $t('adventures.details'),
		media: $t('detail.photos_and_files')
	});

	// Whether something was saved while the editor was open, so the parent hears of it on closing.
	let didSave = $state(false);

	// Photos and files save as they are added: they count too.
	function mediaIds() {
		return [...current.images, ...current.attachments].map((item) => item.id).join();
	}
	let openedMedia = '';
	onMount(() => {
		openedMedia = mediaIds();
	});

	// The details know how to save: the date, the name and the trip are filled in there.
	async function quickAdd() {
		quickAdding = true;
		keepDetails = true;
		await tick();
		await details?.save();
		quickAdding = false;
	}

	function handleSave(event: CustomEvent<Transportation>) {
		current = { ...current, ...event.detail };
		didSave = true;
		if (isEditMode || quickAdding) close();
		else setStep('media');
	}

	function close() {
		if (current.id && (didSave || mediaIds() !== openedMedia)) {
			dispatch(isEditMode ? 'save' : 'create', current);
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
				count: current.images.length + current.attachments.length
			}
		]}
		value={step}
		label={$t('transportation.edit_transportation')}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

{#snippet progress()}
	<EditorSteps
		steps={[
			// Once it is saved the route is changed in the details.
			{ id: 'route', label: stepNames.route, disabled: Boolean(current.id) },
			{ id: 'details', label: stepNames.details },
			{ id: 'media', label: stepNames.media, disabled: !current.id }
		]}
		value={step}
		onChange={(id) => setStep(id as Step)}
	/>
{/snippet}

<AppDialog
	bind:this={dialog}
	size="lg"
	steps
	icon={getTransportationTypeIcon(route.type)}
	title={isEditMode
		? $t('transportation.edit_transportation')
		: $t('transportation.new_transportation')}
	subtitle={isEditMode ? edited?.name : undefined}
	busy={quickAdding}
	isDirty={() => details?.isDirty() ?? false}
	onClose={close}
	toolbar={isEditMode ? tabs : progress}
>
	{#if step === 'route'}
		<RouteStep
			bind:route
			{near}
			{basemapType}
			itineraryDate={visitDate}
			adding={quickAdding}
			onCancel={requestClose}
			onDetails={() => setStep('details')}
			onQuickAdd={quickAdd}
		/>
	{/if}
	{#if keepDetails}
		<div class={step === 'details' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
			<TransportationDetails
				bind:this={details}
				bind:route
				initialTransportation={current}
				currentUser={user}
				{collection}
				isNew={!isEditMode}
				initialVisitDate={visitDate}
				{near}
				on:back={() => (current.id ? requestClose() : setStep('route'))}
				on:save={handleSave}
			/>
		</div>
	{/if}
	{#if step === 'media'}
		<MediaStep
			bind:images={current.images}
			bind:attachments={current.attachments}
			itemName={current.name}
			showBack={!isEditMode}
			on:back={() => setStep('details')}
			on:close={requestClose}
			itemId={current.id}
			contentType="transportation"
			start_date={current.date}
			end_date={current.end_date}
			{user}
		/>
	{/if}
</AppDialog>
