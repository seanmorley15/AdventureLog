<script lang="ts">
	import { t } from 'svelte-i18n';
	import type { Attachment } from 'svelte/attachments';
	import { dragHandle } from 'svelte-dnd-action';
	import type { Checklist, Location, Lodging, Note, Transportation } from '#lib/types.js';
	import {
		formatDisplayDate,
		formatDisplayTime,
		type DateFormatPreference
	} from '#lib/dateFormat.js';
	import { applyDropdownFlip } from '#lib/utils/flipDropdown.js';
	import {
		bookedStart,
		canUnlinkPlace,
		clockValue,
		dateOnly,
		markVisitedAction,
		rowVisit,
		tripVisitState,
		tripVisitStatus,
		visitBadgeDate,
		visitIsPlanned,
		initialTravelers,
		markableToday,
		type LogVisitResult,
		type PlanRow,
		type VisitDetails
	} from '#lib/collections/plan.js';
	import type { Collection, ContentImage } from '#lib/types.js';
	import VisitPhotoDialog from '#lib/components/locations/VisitPhotoDialog.svelte';
	import ImagePlus from '~icons/mdi/image-plus';
	import { rememberedPicks, rememberPicks } from '#lib/collections/traveler-picks.svelte.js';
	import MapMarker from '~icons/mdi/map-marker';
	import Bed from '~icons/mdi/bed';
	import Car from '~icons/mdi/car';
	import Motorbike from '~icons/mdi/motorbike';
	import Airplane from '~icons/mdi/airplane';
	import Train from '~icons/mdi/train';
	import Bus from '~icons/mdi/bus';
	import Ferry from '~icons/mdi/ferry';
	import NoteText from '~icons/mdi/note-text';
	import ListChecks from '~icons/mdi/format-list-checks';
	import DotsVertical from '~icons/mdi/dots-vertical';
	import DragVertical from '~icons/mdi/drag-vertical';
	import CheckCircle from '~icons/mdi/check-circle';
	import CalendarClock from '~icons/mdi/calendar-clock';
	import Close from '~icons/mdi/close';
	import Plus from '~icons/mdi/plus';
	import PersonAvatar from '#lib/components/collections/discussion/PersonAvatar.svelte';
	import TravelerPicker from '#lib/components/locations/TravelerPicker.svelte';
	import LastTravelerConfirm from '#lib/components/locations/LastTravelerConfirm.svelte';
	import { travelerName, travelerPerson } from '#lib/travelers.js';
	import StarInput from '#lib/components/shared/StarInput.svelte';
	import MoneyInput from '#lib/components/shared/MoneyInput.svelte';
	import { DEFAULT_CURRENCY, toMoneyValue } from '#lib/money.js';
	import type { MoneyValue } from '#lib/types.js';
	import { page } from '$app/state';

	interface Props {
		row: PlanRow;
		canModify: boolean;
		dateFormat: DateFormatPreference;
		/** True when the visit date can come from the anchor, so Log visit needs no prompt. */
		hasProjectedDate: boolean;
		/** Rendered on a later day of a span; not draggable and not loggable. */
		continuation?: boolean;
		draggable?: boolean;
		readMode?: boolean;
		collection?: Collection;
		/** The signed-in user, who is pre-checked when logging a visit but may uncheck themselves. */
		currentUserUuid?: string | null;
		onLogVisit?: (
			row: PlanRow,
			date?: string,
			travelerUuids?: string[],
			details?: VisitDetails,
			/** Photos to add to the visit once it is logged. */
			photos?: File[]
		) => Promise<LogVisitResult>;
		/** Change the rating or note of the stop's visit (``PATCH /api/visits/<id>/``); false when it failed. */
		onUpdateVisit?: (visitId: string, fields: VisitDetails) => Promise<boolean>;
		/** The stop's visit's photos changed in its photo dialog. */
		onVisitPhotos?: (visitId: string, images: ContentImage[]) => void;
		/** "I was there too": add the current user to the stop's visit. */
		onJoinVisit?: (visitId: string) => Promise<boolean>;
		/** "I wasn't there": take the current user off the stop's visit. */
		onLeaveVisit?: (visitId: string) => Promise<boolean>;
		onEditObject?: (row: PlanRow) => void;
		onViewObject?: (row: PlanRow) => void;
		onEditPlacement?: (row: PlanRow) => void;
		onToggleOptional?: (row: PlanRow) => void;
		onAddAgain?: (row: PlanRow) => void;
		onRemove?: (row: PlanRow) => void;
		onRemoveFromCollection?: (row: PlanRow) => void;
		/** A removal from the trip is being checked: ``'this'`` row's, or ``'other'`` row's (this one waits). */
		removingFromCollection?: 'this' | 'other' | null;
		/** "Delete location", for a place you may delete (yours, or one you added that is only yours). */
		onDeleteLocation?: (row: PlanRow) => void;
		/** This row's delete is checking who keeps a copy. */
		deletingLocation?: boolean;
		onAddToPlan?: (row: PlanRow) => void;
	}

	let {
		row,
		canModify,
		dateFormat,
		hasProjectedDate,
		continuation = false,
		draggable = false,
		readMode = false,
		collection,
		currentUserUuid = null,
		onLogVisit,
		onUpdateVisit,
		onVisitPhotos,
		onJoinVisit,
		onLeaveVisit,
		onEditObject,
		onViewObject,
		onEditPlacement,
		onToggleOptional,
		onAddAgain,
		onRemove,
		onRemoveFromCollection,
		removingFromCollection = null,
		onDeleteLocation,
		deletingLocation = false,
		onAddToPlan
	}: Props = $props();

	let askingDate = $state(false);
	let logAnchor = $state<HTMLElement | null>(null);
	let logTrigger = $state<HTMLButtonElement | null>(null);
	const uid = $props.id();
	const popoverId = `log-visit-${uid}`;

	/** Close the prompt; focus goes back to Log visit when it was inside (never on a click elsewhere). */
	function closeLogPrompt(returnFocus = true) {
		const focusInside = Boolean(logAnchor?.contains(document.activeElement));
		askingDate = false;
		dateRequired = false;
		if (returnFocus && focusInside) logTrigger?.focus();
	}

	// Opening the popover moves focus to its first field, so a keyboard user is in it.
	const focusFirstField: Attachment<HTMLElement> = (node) => {
		(node.querySelector<HTMLElement>('input, select, textarea') ?? node).focus();
	};

	// The "who went" popover closes on a click anywhere else (which also leaves only one
	// open when another row's Log visit is clicked) and on Escape.
	function dismissOutside(event: PointerEvent) {
		if (askingDate && logAnchor && !logAnchor.contains(event.target as Node)) closeLogPrompt(false);
	}
	function dismissOnEscape(event: KeyboardEvent) {
		if (askingDate && event.key === 'Escape') closeLogPrompt();
	}
	// Read once: the date input is the user's to edit after this.
	// svelte-ignore state_referenced_locally
	let visitDate = $state(markableToday(collection?.timezone));
	let logging = $state(false);
	let joining = $state(false);
	/** The server wanted a date even though the trip seemed to have one. */
	let dateRequired = $state(false);
	let picked = $state<string[]>([]);
	// The optional rating, note and cost in the Mark visited prompt; a cost starts in your currency.
	const defaultCurrency: string = page.data?.user?.default_currency || DEFAULT_CURRENCY;
	const noCost = (): MoneyValue => ({ amount: null, currency: defaultCurrency });
	let markRating = $state<number | null>(null);
	let markNote = $state('');
	let markCost = $state<MoneyValue>(noCost());
	// Photos picked in the prompt, uploaded once the visit is logged.
	let markPhotos = $state<File[]>([]);

	const item = $derived(row.item);
	const name = $derived(
		(row.object && 'name' in row.object ? row.object.name : '') || $t('itinerary.item_not_found')
	);
	const href = $derived.by(() => {
		if (!row.object) return null;
		if (row.type === 'location') return `/locations/${row.objectId}`;
		if (row.type === 'lodging') return `/lodging/${row.objectId}`;
		if (row.type === 'transportation') return `/transportations/${row.objectId}`;
		return null;
	});
	const secondary = $derived.by(() => {
		const obj = row.object;
		if (!obj) return null;
		if (row.type === 'location') return (obj as Location).location ?? null;
		if (row.type === 'lodging') return (obj as Lodging).location ?? null;
		if (row.type === 'transportation') {
			const transport = obj as Transportation;
			const parts = [transport.from_location, transport.to_location].filter(Boolean);
			return parts.length ? parts.join(' → ') : null;
		}
		if (row.type === 'note') {
			const content = (obj as Note).content?.trim();
			return content ? content.slice(0, 120) : null;
		}
		if (row.type === 'checklist') {
			const items = (obj as Checklist).items ?? [];
			if (!items.length) return null;
			return `${items.filter((entry) => entry.is_checked).length}/${items.length}`;
		}
		return null;
	});
	const categoryIcon = $derived(
		row.type === 'location' ? ((row.object as Location | null)?.category?.icon ?? null) : null
	);
	const transportType = $derived(
		row.type === 'transportation' ? ((row.object as Transportation | null)?.type ?? '') : ''
	);
	const spanLabel = $derived.by(() => {
		if (!item?.day_index || !item.span_end_index || item.span_end_index <= item.day_index) {
			return null;
		}
		return $t('itinerary.span', { values: { start: item.day_index, end: item.span_end_index } });
	});
	const timeLabel = $derived.by(() => {
		const start = clockValue(item?.start_time);
		const end = clockValue(item?.end_time);
		if (!start && !end) return null;
		const parts = [start, end].filter(Boolean).map((value) => formatDisplayTime(value, dateFormat));
		return parts.join(' – ');
	});
	// A booking in Ideas keeps its dates: it says when it is booked, in its own zone.
	const bookedLabel = $derived.by(() => {
		if (!item || item.day_index || item.is_global) return null;
		const start = bookedStart(row.type, row.object);
		if (!start) return null;
		const when = [
			formatDisplayDate(start.date, dateFormat),
			start.clock ? formatDisplayTime(start.clock, dateFormat) : ''
		]
			.filter(Boolean)
			.join(' ');
		return $t('itinerary.booked_not_on_day', { values: { when } });
	});
	// The stop's own visit; a location off the plan, or a second stop of one visited elsewhere on
	// the trip, shows the trip's visit to it.
	const shownVisit = $derived(
		row.type === 'location' && collection ? rowVisit(collection, item, row.objectId) : null
	);
	const recordedVisit = $derived(
		row.type === 'location' && collection ? (shownVisit?.id ?? null) : (item?.logged_visit ?? null)
	);
	// A visit records a day that has happened: today in the trip's zone or on this device, whichever
	// is later (the server accepts the same days from the zone the planner sends).
	const today = $derived(markableToday(collection?.timezone));
	const stopDate = $derived(dateOnly(item?.date));
	// Mark visited is for stops, Ideas and unplaced trip locations; not on a day still to come. A
	// viewer on the trip is told to ask an editor instead.
	const markAction = $derived(
		markVisitedAction({
			canModify,
			member: Boolean(
				currentUserUuid &&
				(collection?.collaborators ?? []).some((person) => person.uuid === currentUserUuid)
			),
			continuation,
			isLocation: row.type === 'location',
			logged: Boolean(recordedVisit),
			placed: Boolean(item),
			signedIn: Boolean(currentUserUuid),
			stopDate,
			today
		})
	);
	const canLog = $derived(markAction === 'mark');
	// The date picked for a visit: today or earlier, and within the trip when it has dates.
	const tripStart = $derived(dateOnly(collection?.start_date));
	const tripEnd = $derived(dateOnly(collection?.end_date));
	const maxVisitDate = $derived(tripEnd && tripEnd < today ? tripEnd : today);
	/** The stop has a logged visit; whether it reads as yours is ``visitState``. */
	const isLogged = $derived(row.type === 'location' && Boolean(recordedVisit));

	const collaborators = $derived(collection?.collaborators ?? []);
	const hasCompany = $derived(collaborators.some((person) => person.uuid !== currentUserUuid));
	// Without a date to ask for or people to pick, Log visit just logs.
	// A visit needs someone on it: the prompt cannot be submitted with nobody checked.
	const noTravelers = $derived(collaborators.length > 0 && picked.length === 0);
	// The people picked last time on this trip: Log visit then logs with them in one tap.
	const remembered = $derived(
		collection && hasCompany
			? rememberedPicks(
					collection.id,
					collaborators.map((person) => person.uuid),
					currentUserUuid ?? null
				)
			: []
	);
	const oneTap = $derived(remembered.length > 0 && hasProjectedDate);
	const rememberedNames = $derived(
		remembered
			.map((uuid) => {
				if (uuid === currentUserUuid) return $t('itinerary.you_lowercase');
				const person = collaborators.find((entry) => entry.uuid === uuid);
				return person ? travelerName(person) : null;
			})
			.filter(Boolean)
			.join(', ')
	);
	const needsPrompt = $derived((hasCompany && !oneTap) || !hasProjectedDate);

	const visit = $derived(shownVisit?.visit ?? null);
	// A visit that has not started yet (older data) reads "Planned", not visited.
	const planned = $derived(isLogged && visitIsPlanned(visit));
	const travelers = $derived(visit?.travelers ?? []);
	// The trip's visits to this location (``tripVisitState``): green "Visited" when they include
	// you, otherwise it names who went.
	const tripLocation = $derived(
		row.type === 'location'
			? ((collection?.locations ?? []).find((entry) => String(entry.id) === row.objectId) ?? null)
			: null
	);
	const tripState = $derived(tripVisitState(tripLocation));
	const visitState = $derived(isLogged ? tripVisitStatus(tripLocation, visit) : null);
	const visitLabel = $derived.by(() => {
		if (planned) return $t('itinerary.visit_planned');
		if (visitState === 'visited') return $t('itinerary.visited');
		const names = (
			tripState ? tripState.others.map((person) => person.name) : travelers.map(travelerName)
		).join(', ');
		return names
			? $t('itinerary.visited_by', { values: { names } })
			: $t('itinerary.visited_by_others');
	});
	// An Ideas or undated row says when it was visited, and so does a stop visited on another day.
	const visitDay = $derived(isLogged ? visitBadgeDate(stopDate, visit, tripState) : null);
	const visitOn = $derived(visitDay ? formatDisplayDate(visitDay, dateFormat) : null);
	const canJoin = $derived(
		isLogged &&
			!planned &&
			!continuation &&
			Boolean(currentUserUuid && onJoinVisit) &&
			travelers.length > 0 &&
			!travelers.some((person) => person.uuid === currentUserUuid)
	);

	const canLeave = $derived(
		isLogged &&
			!planned &&
			!continuation &&
			Boolean(currentUserUuid && onLeaveVisit) &&
			travelers.some((person) => person.uuid === currentUserUuid)
	);
	// Nobody else on it: leaving deletes the visit, so it is confirmed first.
	const aloneOnVisit = $derived(
		canLeave && travelers.every((person) => person.uuid === currentUserUuid)
	);
	let confirmingLeave = $state(false);

	function askLeave() {
		if (joining) return;
		if (aloneOnVisit) confirmingLeave = true;
		else void leaveVisit();
	}

	async function leaveVisit() {
		if (!onLeaveVisit || !recordedVisit || joining) return;
		joining = true;
		try {
			await onLeaveVisit(recordedVisit);
		} finally {
			joining = false;
		}
	}

	async function joinVisit() {
		if (!onJoinVisit || !recordedVisit || joining) return;
		joining = true;
		try {
			await onJoinVisit(recordedVisit);
		} finally {
			joining = false;
		}
	}

	/** Log with exactly ``people`` (the current user may be off); nothing sent means just you. */
	async function logVisit(
		date?: string,
		people: string[] | undefined = hasCompany ? picked : undefined,
		details?: VisitDetails,
		photos: File[] = []
	) {
		if (!onLogVisit || logging) return;
		logging = true;
		try {
			if (askingDate && noTravelers) return;
			const result = await onLogVisit(row, date, people, details, photos);
			if (result === 'date_required') {
				// Ask for the date, keeping who they just checked.
				openPrompt(true, people);
			} else if (result === 'ok') {
				askingDate = false;
				dateRequired = false;
				if (people && collection) rememberPicks(collection.id, currentUserUuid ?? null, people);
			}
		} finally {
			logging = false;
		}
	}

	/** Open the prompt with ``keep`` checked, or else the last picks that are still on the trip. */
	function openPrompt(required = false, keep?: string[]) {
		dateRequired = required;
		// Keep the picked date on a day that has happened, within the trip.
		if (visitDate > maxVisitDate) visitDate = maxVisitDate;
		if (tripStart && visitDate < tripStart) visitDate = tripStart;
		// Reopened for the date the server asked for, the rating, note and cost typed stay.
		if (!required) {
			markRating = null;
			markNote = '';
			markCost = noCost();
			markPhotos = [];
		}
		picked = collection
			? initialTravelers(
					collection.id,
					collaborators.map((person) => person.uuid),
					currentUserUuid ?? null,
					keep
				)
			: (keep ?? []);
		askingDate = true;
	}

	function handleLogClick() {
		if (oneTap) {
			// One tap: the same people as last time. "Change" next to it opens the picker.
			void logVisit(undefined, [...remembered]);
		} else if (needsPrompt) {
			openPrompt();
		} else {
			void logVisit();
		}
	}

	function confirmDate(event: SubmitEvent) {
		event.preventDefault();
		// Only what was entered in the prompt: nothing when the rating, note and cost are left blank.
		const note = askingDate && hasCompany ? markNote.trim() : '';
		const rating = askingDate && hasCompany ? markRating : null;
		const cost = askingDate && hasCompany ? markCost : noCost();
		const details =
			rating !== null || note || cost.amount !== null
				? {
						...(rating !== null ? { rating } : {}),
						...(note ? { notes: note } : {}),
						...(cost.amount !== null ? { cost: cost.amount, cost_currency: cost.currency } : {})
					}
				: undefined;
		const photos = askingDate && hasCompany ? markPhotos : [];
		if (hasProjectedDate && !dateRequired) void logVisit(undefined, undefined, details, photos);
		else if (visitDate) void logVisit(visitDate, undefined, details, photos);
	}

	// The visit's rating, note and cost on a visited row, changed from the ⋯ menu's dialog, which stays open
	// until the save lands (or fails: the planner says why).
	const canEditVisit = $derived(
		Boolean(onUpdateVisit && canModify && !readMode && currentUserUuid && recordedVisit && visit)
	);
	let savingVisit = $state(false);
	let editingVisit = $state(false);
	let draftRating = $state<number | null>(null);
	let draftNotes = $state('');
	let draftCost = $state<MoneyValue>(noCost());
	let managingPhotos = $state(false);
	const visitRating = $derived(visit?.rating ?? null);
	const visitNotes = $derived(visit?.notes ?? '');
	const showVisitMeta = $derived(isLogged && !planned && !continuation);

	async function saveVisit(fields: VisitDetails) {
		if (!onUpdateVisit || !recordedVisit || savingVisit) return;
		savingVisit = true;
		try {
			if (await onUpdateVisit(recordedVisit, fields)) editingVisit = false;
		} finally {
			savingVisit = false;
		}
	}

	function openVisitEditor() {
		draftRating = visitRating;
		draftNotes = visitNotes;
		draftCost = toMoneyValue(visit?.cost ?? null, visit?.cost_currency, defaultCurrency);
		managingPhotos = false;
		editingVisit = true;
	}
</script>

<svelte:window onpointerdown={dismissOutside} onkeydown={dismissOnEscape} />

<div
	id={!continuation && row.type
		? `plan-${row.type}-${row.objectId}-day-${item?.day_index ?? 'ideas'}`
		: undefined}
	class={[
		'flex flex-wrap items-center gap-2 rounded-xl border px-3 py-2.5 sm:flex-nowrap',
		continuation
			? 'border-dashed border-base-300 bg-base-100/70'
			: 'border-base-300/80 bg-base-100 shadow-sm'
	]}
>
	<div class={['flex min-w-0 flex-1 items-center gap-2', item?.is_optional && 'opacity-80']}>
		{#if draggable && canModify}
			<span
				use:dragHandle
				class="flex h-8 w-6 shrink-0 items-center justify-center rounded text-base-content/40 hover:text-base-content"
				aria-label={$t('itinerary.drag_to_reorder')}
				title={$t('itinerary.drag_to_reorder')}
			>
				<DragVertical class="h-5 w-5" />
			</span>
		{/if}

		<div
			class={[
				'flex h-8 w-8 shrink-0 items-center justify-center rounded-full',
				row.type === 'lodging' && 'bg-info/15 text-info',
				row.type === 'transportation' && 'bg-secondary/15 text-secondary',
				row.type === 'location' && 'bg-primary/15 text-primary',
				(row.type === 'note' || row.type === 'checklist') && 'bg-base-300 text-base-content'
			]}
		>
			{#if row.type === 'location'}
				{#if categoryIcon}
					<span class="text-base leading-none">{categoryIcon}</span>
				{:else}
					<MapMarker class="h-4 w-4" />
				{/if}
			{:else if row.type === 'lodging'}
				<Bed class="h-4 w-4" />
			{:else if row.type === 'transportation'}
				{#if transportType === 'plane'}
					<Airplane class="h-4 w-4" />
				{:else if transportType === 'train'}
					<Train class="h-4 w-4" />
				{:else if transportType === 'bus'}
					<Bus class="h-4 w-4" />
				{:else if transportType === 'motorcycle'}
					<Motorbike class="h-4 w-4" />
				{:else if transportType === 'boat'}
					<Ferry class="h-4 w-4" />
				{:else}
					<Car class="h-4 w-4" />
				{/if}
			{:else if row.type === 'note'}
				<NoteText class="h-4 w-4" />
			{:else}
				<ListChecks class="h-4 w-4" />
			{/if}
		</div>

		<div class="min-w-0 flex-1">
			<div class="flex flex-wrap items-center gap-x-2 gap-y-1">
				{#if href}
					<a {href} class="truncate font-semibold hover:text-primary">{name}</a>
				{:else if (onViewObject || onEditObject) && row.object}
					<button
						type="button"
						class="truncate text-left font-semibold hover:text-primary"
						onclick={() => (onViewObject ?? onEditObject)?.(row)}
					>
						{name}
					</button>
				{:else}
					<span class="truncate font-semibold">{name}</span>
				{/if}
				{#if item?.is_optional}
					<span class="badge badge-outline badge-sm">{$t('itinerary.optional')}</span>
				{/if}
				{#if timeLabel}
					<span class="badge badge-ghost badge-sm">{timeLabel}</span>
				{/if}
				{#if spanLabel}
					<span class="badge badge-info badge-outline badge-sm">{spanLabel}</span>
				{/if}
			</div>
			{#if continuation && item?.day_index}
				<p class="truncate text-xs opacity-60">
					{row.type === 'lodging'
						? $t('itinerary.staying_overnight')
						: $t('itinerary.continues_from', { values: { n: item.day_index } })}
				</p>
			{:else if secondary}
				<!-- The visit's rating and a note mark ride on this line only, never adding one of their own,
				     and come first so a long address cut off never takes them with it. "Add visit details"
				     in the menu changes them (and the cost, never shown here). -->
				<p class="truncate text-xs opacity-60">
					{#if showVisitMeta && visitRating}★ {visitRating}{/if}{#if showVisitMeta && visitNotes}
						<span title={visitNotes} aria-label={$t('adventures.note')} role="img"
							><NoteText class="mx-0.5 inline h-3 w-3 align-[-2px]" /></span
						>{/if}{#if showVisitMeta && (visitRating || visitNotes)}
						·
					{/if}{secondary}
				</p>
			{/if}
			{#if bookedLabel}
				<p class="truncate text-xs opacity-60">{bookedLabel}</p>
			{/if}
		</div>
	</div>

	<!-- Below sm the visit status and its actions wrap onto their own line, under the name. -->
	{#if isLogged || canLog || markAction === 'ask_editor'}
		<div
			class="flex shrink-0 items-center gap-1 max-sm:order-last max-sm:w-full max-sm:flex-wrap max-sm:justify-end"
		>
			{#if isLogged}
				<a
					href={`/locations/${row.objectId}#visit-${recordedVisit}`}
					class={[
						'badge gap-1 px-2 py-3 font-medium',
						!planned && visitState === 'visited' ? 'badge-success' : 'badge-ghost'
					]}
				>
					{#if planned}
						<CalendarClock class="h-3.5 w-3.5" />
					{:else}
						<CheckCircle class="h-3.5 w-3.5" />
					{/if}
					{visitLabel}{#if visitOn}<span class="font-normal opacity-80">· {visitOn}</span>{/if}
				</a>
				{#if travelers.length}
					<span
						class="flex -space-x-1.5"
						role="img"
						aria-label="{$t('visits.who_was_there')}: {travelers.map(travelerName).join(', ')}"
					>
						{#each travelers as person, index (person.uuid)}
							<!-- On a phone only the first two show, then "+N". -->
							<span title={travelerName(person)} class={[index >= 2 && 'max-sm:hidden']}>
								<PersonAvatar person={travelerPerson(person)} size="xs" linked={false} />
							</span>
						{/each}
						{#if travelers.length > 2}
							<span
								class="z-10 grid h-6 min-w-6 place-items-center rounded-full bg-base-300 px-1 text-[10px] font-medium sm:hidden"
								aria-hidden="true"
							>
								+{travelers.length - 2}
							</span>
						{/if}
					</span>
				{/if}
				{#if canJoin}
					<button type="button" class="btn btn-sm btn-ghost" disabled={joining} onclick={joinVisit}>
						{#if joining}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('visits.i_was_there_too')}
					</button>
				{:else if canLeave}
					<button type="button" class="btn btn-sm btn-ghost" disabled={joining} onclick={askLeave}>
						{#if joining}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('visits.i_wasnt_there')}
					</button>
				{/if}
			{:else if canLog && askingDate && !hasCompany}
				<form class="join" onsubmit={confirmDate}>
					<input
						type="date"
						class="input input-sm join-item w-36"
						bind:value={visitDate}
						min={tripStart ?? undefined}
						max={maxVisitDate}
						aria-label={$t('itinerary.visit_date')}
						required
					/>
					<button type="submit" class="btn btn-sm btn-primary join-item" disabled={logging}>
						{#if logging}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('itinerary.log')}
					</button>
					<button
						type="button"
						class="btn btn-sm btn-ghost join-item"
						aria-label={$t('about.close')}
						onclick={() => closeLogPrompt()}
					>
						<Close class="h-4 w-4" />
					</button>
				</form>
			{:else if canLog}
				<div class="relative flex flex-wrap items-center justify-end" bind:this={logAnchor}>
					<button
						bind:this={logTrigger}
						type="button"
						class="btn btn-sm btn-ghost"
						disabled={logging}
						aria-haspopup={needsPrompt ? 'dialog' : undefined}
						aria-expanded={needsPrompt ? askingDate : undefined}
						aria-controls={askingDate ? popoverId : undefined}
						onclick={handleLogClick}
					>
						{#if logging}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('itinerary.log_visit')}
					</button>
					{#if oneTap && !askingDate}
						<span class="ml-1 text-xs text-base-content/60">
							{$t('itinerary.log_with', { values: { names: rememberedNames } })}
							<span aria-hidden="true">·</span>
							<button
								type="button"
								class="link link-hover text-xs"
								aria-label={$t('itinerary.change_who_went')}
								disabled={logging}
								onclick={() => openPrompt()}
							>
								{$t('itinerary.change')}
							</button>
						</span>
					{/if}
					{#if askingDate}
						<div
							id={popoverId}
							role="dialog"
							aria-labelledby="{popoverId}-title"
							tabindex="-1"
							class="absolute right-0 top-full z-[250] mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-box border border-base-300 bg-base-100 p-3 shadow-lg"
							{@attach focusFirstField}
						>
							<form class="flex flex-col gap-3" onsubmit={confirmDate}>
								<!-- Closed by the Close button below, Escape, or a click outside. -->
								<p id="{popoverId}-title" class="text-sm font-medium">
									{$t('visits.who_was_there')}
								</p>
								<TravelerPicker
									candidates={collaborators}
									bind:selected={picked}
									{currentUserUuid}
									hideLegend
								/>
								<StarInput
									value={markRating}
									onchange={(value) => (markRating = value)}
									label={$t('visits.visit_rating')}
								/>
								<input
									type="text"
									class="input input-sm w-full"
									bind:value={markNote}
									placeholder={$t('adventures.note')}
									aria-label={$t('adventures.note')}
								/>
								<MoneyInput
									label={$t('visits.visit_cost')}
									value={markCost}
									{defaultCurrency}
									on:change={(event) => (markCost = event.detail)}
								/>
								<!-- Uploaded once the visit is logged: it does not exist yet. -->
								<label class="flex flex-col gap-1 text-sm">
									<span class="text-base-content/70">{$t('visits.add_photos')}</span>
									<input
										type="file"
										accept="image/*"
										multiple
										class="file-input file-input-sm w-full"
										onchange={(event) => (markPhotos = Array.from(event.currentTarget.files ?? []))}
									/>
								</label>
								{#if !hasProjectedDate || dateRequired}
									<input
										type="date"
										class="input input-sm w-full pr-3"
										bind:value={visitDate}
										min={tripStart ?? undefined}
										max={maxVisitDate}
										aria-label={$t('itinerary.visit_date')}
										required
									/>
								{/if}
								<div class="flex justify-end gap-2">
									<button
										type="button"
										class="btn btn-sm btn-ghost"
										onclick={() => closeLogPrompt()}
									>
										{$t('about.close')}
									</button>
									<button
										type="submit"
										class="btn btn-sm btn-primary"
										disabled={logging || noTravelers}
									>
										{#if logging}
											<span class="loading loading-spinner loading-xs"></span>
										{/if}
										{$t('itinerary.log')}
									</button>
								</div>
							</form>
						</div>
					{/if}
				</div>
			{:else if markAction === 'ask_editor'}
				<span class="text-xs text-base-content/60">{$t('itinerary.ask_editor_to_mark')}</span>
			{/if}
		</div>
	{/if}

	<div class="ml-auto flex shrink-0 items-center gap-1">
		{#if canModify && !readMode && !item && onAddToPlan}
			<button type="button" class="btn btn-sm btn-ghost gap-1" onclick={() => onAddToPlan?.(row)}>
				<Plus class="h-4 w-4" />
				<span class="hidden sm:inline">{$t('itinerary.add_to_plan')}</span>
			</button>
		{/if}

		{#if canModify && !readMode && (item || onEditObject)}
			<div
				class="dropdown dropdown-end relative z-50 focus-within:z-[200]"
				role="group"
				onpointerdown={(e) => applyDropdownFlip(e.currentTarget)}
			>
				<div
					tabindex="0"
					role="button"
					class="btn btn-sm btn-ghost btn-square"
					aria-label={$t('itinerary.item_actions')}
					title={$t('itinerary.item_actions')}
				>
					<DotsVertical class="h-4 w-4" />
				</div>
				<ul
					tabindex="-1"
					class="dropdown-content menu z-[9999] w-56 rounded-box border border-base-300 bg-base-100 p-2 shadow-lg max-h-[min(24rem,calc(100vh-2rem))] overflow-y-auto"
					role="menu"
				>
					{#if row.object && onEditObject}
						<li>
							<button type="button" role="menuitem" onclick={() => onEditObject?.(row)}>
								{$t('itinerary.edit_details')}
							</button>
						</li>
					{/if}
					{#if canEditVisit && !planned && !continuation}
						<li>
							<button type="button" role="menuitem" onclick={openVisitEditor}>
								{$t('visits.add_visit_details')}
							</button>
						</li>
					{/if}
					{#if item}
						<li>
							<button type="button" role="menuitem" onclick={() => onEditPlacement?.(row)}>
								{$t('itinerary.edit_placement')}
							</button>
						</li>
						{#if !continuation && !item.is_global}
							<li>
								<button type="button" role="menuitem" onclick={() => onToggleOptional?.(row)}>
									{item.is_optional ? $t('itinerary.mark_required') : $t('itinerary.mark_optional')}
								</button>
							</li>
						{/if}
						{#if row.type === 'location'}
							<li>
								<button type="button" role="menuitem" onclick={() => onAddAgain?.(row)}>
									{$t('itinerary.add_again')}
								</button>
							</li>
						{/if}
						<li>
							<button
								type="button"
								role="menuitem"
								class="text-error"
								onclick={() => onRemove?.(row)}
							>
								{$t('itinerary.remove_from_plan')}
							</button>
						</li>
						{#if row.type === 'location' && canUnlinkPlace(collection, row, currentUserUuid)}
							<li>
								<button
									type="button"
									role="menuitem"
									class="text-error"
									disabled={removingFromCollection !== null}
									aria-busy={removingFromCollection === 'this'}
									onclick={() => onRemoveFromCollection?.(row)}
								>
									{#if removingFromCollection === 'this'}
										<span class="loading loading-spinner loading-xs"></span>
									{/if}
									{$t('adventures.remove_from_collection')}
								</button>
							</li>
						{/if}
						{#if row.type === 'location' && onDeleteLocation && (row.object as Location | null)?.can_delete}
							<li>
								<button
									type="button"
									role="menuitem"
									class="text-error"
									disabled={removingFromCollection !== null || deletingLocation}
									aria-busy={deletingLocation}
									onclick={() => onDeleteLocation?.(row)}
								>
									{#if deletingLocation}
										<span class="loading loading-spinner loading-xs"></span>
									{/if}
									{$t('adventures.delete_location_short')}
								</button>
							</li>
						{/if}
					{/if}
				</ul>
			</div>
		{/if}
	</div>

	<!-- Inside the row, so a drag-and-drop list still sees one element per row. -->
	{#if editingVisit}
		<dialog
			class="modal"
			aria-labelledby="{popoverId}-visit"
			{@attach (node: HTMLDialogElement) => node.showModal()}
			oncancel={(event) => {
				// Escape in the photo dialog closes only that.
				if (managingPhotos) event.preventDefault();
			}}
			onclose={() => (editingVisit = false)}
		>
			<form
				class="modal-box flex max-w-sm flex-col gap-3"
				onsubmit={(event) => {
					event.preventDefault();
					void saveVisit({
						rating: draftRating,
						notes: draftNotes.trim(),
						cost: draftCost.amount,
						cost_currency: draftCost.currency || defaultCurrency
					});
				}}
			>
				<div>
					<h3 id="{popoverId}-visit" class="text-lg font-bold">{$t('visits.add_visit_details')}</h3>
					<p class="text-sm opacity-70">{name}</p>
				</div>
				<StarInput
					value={draftRating}
					onchange={(value) => (draftRating = value)}
					label={$t('visits.visit_rating')}
					disabled={savingVisit}
				/>
				<textarea
					class="textarea w-full"
					rows="3"
					bind:value={draftNotes}
					placeholder={$t('adventures.note')}
					aria-label={$t('adventures.note')}
					disabled={savingVisit}
				></textarea>
				<MoneyInput
					label={$t('visits.visit_cost')}
					value={draftCost}
					{defaultCurrency}
					on:change={(event) => (draftCost = event.detail)}
				/>
				<button
					type="button"
					class="btn btn-sm btn-outline gap-2 self-start"
					disabled={savingVisit}
					onclick={() => (managingPhotos = true)}
				>
					<ImagePlus class="h-4 w-4" aria-hidden="true" />
					{$t('visits.add_photos')}
				</button>
				<div class="modal-action mt-0">
					<button
						type="button"
						class="btn btn-sm btn-ghost"
						disabled={savingVisit}
						onclick={() => (editingVisit = false)}
					>
						{$t('adventures.cancel')}
					</button>
					<button type="submit" class="btn btn-sm btn-primary" disabled={savingVisit}>
						{#if savingVisit}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t('notes.save')}
					</button>
				</div>
			</form>
			<!-- Inside the details dialog, which is in the top layer, so it shows above it. -->
			{#if managingPhotos && visit}
				<VisitPhotoDialog
					{visit}
					{name}
					onchange={(images) => onVisitPhotos?.(visit.id, images)}
					onClose={() => (managingPhotos = false)}
				/>
			{/if}
		</dialog>
	{/if}
	{#if confirmingLeave}
		<LastTravelerConfirm
			onconfirm={() => {
				confirmingLeave = false;
				void leaveVisit();
			}}
			onclose={() => (confirmingLeave = false)}
		/>
	{/if}
</div>
