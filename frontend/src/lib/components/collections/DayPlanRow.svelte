<script lang="ts">
	import DateInput from '#lib/components/shared/DateInput.svelte';
	import Pencil from '~icons/mdi/pencil';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { t } from 'svelte-i18n';
	import type { Attachment } from 'svelte/attachments';
	import { dragHandle } from 'svelte-dnd-action';
	import type { Checklist, Location, Lodging, Note, Transportation } from '#lib/types.js';
	import {
		formatDisplayDate,
		formatDisplayTime,
		type DateFormatPreference
	} from '#lib/dateFormat.js';
	import { stripMarkdown } from '#lib/markdown.js';
	import Menu from '#lib/components/shared/Menu.svelte';
	import {
		bookedStart,
		bookedEnd,
		clockValue,
		dateOnly,
		daysBetween,
		missedStopTarget,
		dayPinColor,
		directionsUrl,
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
	import { bookingMark } from '#lib/collections/plan-labels.js';
	import type { Collection } from '#lib/types.js';
	import VisitPhotoDialog from '#lib/components/locations/VisitPhotoDialog.svelte';
	import ImagePlus from '~icons/mdi/image-plus';
	import { rememberedPicks, rememberPicks } from '#lib/collections/traveler-picks.svelte.js';
	import MapMarker from '~icons/mdi/map-marker';
	import Directions from '~icons/mdi/directions';
	import Bed from '~icons/mdi/bed';
	import Car from '~icons/mdi/car';
	import Motorbike from '~icons/mdi/motorbike';
	import Airplane from '~icons/mdi/airplane';
	import Train from '~icons/mdi/train';
	import Bus from '~icons/mdi/bus';
	import Ferry from '~icons/mdi/ferry';
	import NoteText from '~icons/mdi/note-text';
	import ListChecks from '~icons/mdi/format-list-checks';
	import DotsHorizontal from '~icons/mdi/dots-horizontal';
	import DragVertical from '~icons/mdi/drag-vertical';
	import CheckCircle from '~icons/mdi/check-circle';
	import CalendarClock from '~icons/mdi/calendar-clock';
	import Close from '~icons/mdi/close';
	import CalendarPlus from '~icons/mdi/calendar-plus';
	import CheckCircleOutline from '~icons/mdi/check-circle-outline';
	import PersonAvatar from '#lib/components/collections/discussion/PersonAvatar.svelte';
	import TravelerPicker from '#lib/components/locations/TravelerPicker.svelte';
	import LastTravelerConfirm from '#lib/components/locations/LastTravelerConfirm.svelte';
	import { travelerName, travelerPerson } from '#lib/travelers.js';
	import VisitDetailsFields, {
		visitCostValue
	} from '#lib/components/locations/VisitDetailsFields.svelte';

	interface Props {
		row: PlanRow;
		canModify: boolean;
		dateFormat: DateFormatPreference;
		/** True when the visit date can come from the anchor, so Log visit needs no prompt. */
		hasProjectedDate: boolean;
		/** Rendered on a later day of a span; not draggable and not loggable. */
		continuation?: boolean;
		/** The plan day this row is rendered on (a continuation row's own day, for "Night n of N"). */
		dayIndex?: number | null;
		/** This location's number on the map, while its day is the one selected there. */
		stopNumber?: number;
		draggable?: boolean;
		readMode?: boolean;
		collection?: Collection;
		/** The signed-in user, who is pre-checked when logging a visit but may uncheck themselves. */
		currentUserUuid?: string | null;
		onLogVisit?: (row: PlanRow, date?: string, travelerUuids?: string[]) => Promise<LogVisitResult>;
		/** Change the stop's visit's rating, note or cost (``PATCH /api/visits/<id>/``); false when it failed. */
		onUpdateVisit?: (visitId: string, fields: VisitDetails) => Promise<boolean>;
		/** The stop's visit's photos changed in its photo dialog. */
		onVisitPhotos?: () => void;
		/** "I was there too": add the current user to the stop's visit. */
		onJoinVisit?: (visitId: string) => Promise<boolean>;
		/** "I wasn't there": take the current user off the stop's visit. */
		onLeaveVisit?: (visitId: string) => Promise<boolean>;
		onEditObject?: (row: PlanRow) => void;
		onViewObject?: (row: PlanRow) => void;
		/** "Day and time…": where the row sits, and when. */
		onEditPlacement?: (row: PlanRow) => void;
		/** "Move to today" for a missed past stop, to the given day. */
		onMoveToDay?: (row: PlanRow, dayIndex: number) => void;
		onMoveToIdeas?: (row: PlanRow) => void;
		onAddAgain?: (row: PlanRow) => void;
		/** "Remove…": off the plan, out of the collection, or gone for good. The planner asks which. */
		onRemove?: (row: PlanRow) => void;
	}

	let {
		row,
		canModify,
		dateFormat,
		hasProjectedDate,
		continuation = false,
		dayIndex = null,
		stopNumber,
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
		onMoveToDay,
		onMoveToIdeas,
		onAddAgain,
		onRemove
	}: Props = $props();

	const TITLE =
		"line-clamp-2 leading-snug font-semibold wrap-anywhere hover:text-primary after:absolute after:inset-0 after:content-['']";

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
			return content ? stripMarkdown(content, 120) : null;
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
		// Only its first day says how long it is; a stay counts nights.
		if (continuation) return null;
		if (row.type === 'lodging') {
			return $t('itinerary.n_nights', {
				values: { count: item.span_end_index - item.day_index + 1 }
			});
		}
		return $t('itinerary.span', { values: { start: item.day_index, end: item.span_end_index } });
	});
	// A booking's own times, in the booking's zone, when the placement has none of its own. An
	// arrival on a later local day says so ("22:00 → 06:00 +1").
	const bookingTimeLabel = $derived.by(() => {
		if (!item?.day_index || (row.type !== 'transportation' && row.type !== 'lodging')) return null;
		if (continuation) return null;
		const start = bookedStart(row.type, row.object);
		const end = row.type === 'transportation' ? bookedEnd(row.type, row.object) : null;
		const show = (b: typeof start) =>
			b?.clock
				? formatDisplayTime(b.clock, dateFormat) +
					(b.abbrev && b.zone !== collection?.timezone ? ` ${b.abbrev}` : '')
				: null;
		const later = start && end?.clock ? daysBetween(start.date, end.date) : 0;
		const arrival = show(end);
		return (
			[show(start), arrival && later > 0 ? `${arrival}\u00a0+${later}` : arrival]
				.filter(Boolean)
				.join(' → ') || null
		);
	});
	// A stay or an overnight journey says what happens on this day, not its whole range.
	const markLabel = $derived.by(() => {
		const mark = bookingMark(row.type, row.object, item, dayIndex ?? item?.day_index);
		if (!mark) return null;
		if (mark.kind === 'night') {
			return $t('itinerary.night_of', { values: { n: mark.n, total: mark.of } });
		}
		if (!mark.clock) return $t(`itinerary.${mark.kind}`);
		const zone = mark.abbrev && !inTripZone ? ` ${mark.abbrev}` : '';
		return $t(`itinerary.${mark.kind}_at`, {
			values: { time: formatDisplayTime(mark.clock, dateFormat) + zone }
		});
	});
	/** The booking's own zone is the trip's, so its times need no zone name. */
	const inTripZone = $derived.by(() => {
		const zone = (bookedStart(row.type, row.object) ?? bookedEnd(row.type, row.object))?.zone;
		return !zone || zone === collection?.timezone;
	});
	const timeLabel = $derived.by(() => {
		if (markLabel) return markLabel;
		if (continuation) {
			return $t('itinerary.continues_from', { values: { n: item?.day_index ?? 1 } });
		}
		const start = clockValue(item?.start_time);
		const end = clockValue(item?.end_time);
		if (!start && !end) return bookingTimeLabel;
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
	const tripStart = $derived(dateOnly(collection?.start_date));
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
			// Before the trip starts nothing in Ideas can have been visited either.
			stopDate: stopDate ?? tripStart,
			today
		})
	);
	const canLog = $derived(markAction === 'mark');
	// The date picked for a visit: today or earlier, and within the trip when it has dates.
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

	// A missed past stop (placed, not visited, on an earlier date) offers Move to today mid-trip.
	const moveToToday = $derived(
		collection && row.type === 'location'
			? missedStopTarget(collection, item, Boolean(recordedVisit))
			: null
	);

	const showMenu = $derived(canModify && !readMode && Boolean(item || onEditObject));
	/** In Ideas, on the plan or only in the collection: the next step is giving it a day. */
	const inIdeas = $derived(!item || (!item.day_index && !item.is_global));
	const directionsHref = $derived(
		directionsUrl(
			row.type,
			row.object,
			typeof navigator !== 'undefined' && /iPhone|iPad|iPod|Macintosh/.test(navigator.userAgent)
		)
	);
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

	// Only what needs words gets a line of its own on phones: who went, or picking a date.
	const visitLine = $derived(
		isLogged
			? (hasCompany && travelers.length > 0) || Boolean(visitOn)
			: markAction === 'ask_editor' || (canLog && (oneTap || (askingDate && !hasCompany)))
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
		people: string[] | undefined = hasCompany ? picked : undefined
	) {
		if (!onLogVisit || logging) return;
		logging = true;
		try {
			if (askingDate && noTravelers) return;
			const result = await onLogVisit(row, date, people);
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
		if (hasProjectedDate && !dateRequired) void logVisit();
		else if (visitDate) void logVisit(visitDate);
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
	let draftCost = $state(visitCostValue());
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
		draftCost = visitCostValue(visit);
		managingPhotos = false;
		editingVisit = true;
	}
</script>

<svelte:window onpointerdown={dismissOutside} onkeydown={dismissOnEscape} />

<div
	data-plan-row={row.id}
	id={!continuation && row.type
		? `plan-${row.type}-${row.objectId}-day-${item?.day_index ?? 'ideas'}`
		: undefined}
	class={[
		'flex items-center gap-x-1 gap-y-1.5 rounded-xl border px-2.5 sm:flex-nowrap',
		visitLine && 'flex-wrap',
		continuation
			? 'border-dashed border-base-300 bg-base-100/70 py-1.5'
			: 'border-base-300 bg-base-100 py-2 shadow-sm transition-colors hover:border-primary/40'
	]}
>
	<!-- The whole block opens the item: its title's link is stretched over it. -->
	<div
		class={['relative flex min-w-0 flex-1 items-center gap-2', item?.is_optional && 'opacity-80']}
	>
		{#if draggable && canModify}
			<span
				use:dragHandle
				class="relative z-10 -ms-1 flex h-10 w-6 shrink-0 items-center justify-center rounded text-base-content/40 hover:text-base-content"
				aria-label={$t('itinerary.drag_to_reorder')}
				title={$t('itinerary.drag_to_reorder')}
			>
				<DragVertical class="h-5 w-5" />
			</span>
		{/if}

		<div
			class={[
				'relative flex shrink-0 items-center justify-center rounded-lg',
				continuation ? 'h-7 w-7' : 'h-9 w-9',
				row.type === 'lodging' && 'bg-info/15 text-info',
				row.type === 'transportation' && 'bg-secondary/15 text-secondary',
				row.type === 'location' && 'bg-primary/15 text-primary',
				(row.type === 'note' || row.type === 'checklist') && 'bg-base-300 text-base-content'
			]}
		>
			{#if row.type === 'location'}
				{#if categoryIcon}
					<span class="text-lg leading-none">{categoryIcon}</span>
				{:else}
					<MapMarker class="h-5 w-5" />
				{/if}
			{:else if row.type === 'lodging'}
				<Bed class="h-5 w-5" />
			{:else if row.type === 'transportation'}
				{#if transportType === 'plane'}
					<Airplane class="h-5 w-5" />
				{:else if transportType === 'train'}
					<Train class="h-5 w-5" />
				{:else if transportType === 'bus'}
					<Bus class="h-5 w-5" />
				{:else if transportType === 'motorcycle'}
					<Motorbike class="h-5 w-5" />
				{:else if transportType === 'boat'}
					<Ferry class="h-5 w-5" />
				{:else}
					<Car class="h-5 w-5" />
				{/if}
			{:else if row.type === 'note'}
				<NoteText class="h-5 w-5" />
			{:else}
				<ListChecks class="h-5 w-5" />
			{/if}
			{#if stopNumber}
				<span
					class="absolute -top-1.5 -start-1.5 grid h-5 min-w-5 place-items-center rounded-full px-1 text-[11px] leading-none font-bold text-white ring-2 ring-base-100"
					style:background={dayPinColor(dayIndex ?? item?.day_index ?? 1)}
				>
					{stopNumber}
				</span>
			{/if}
		</div>

		<div class="min-w-0 flex-1">
			<div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
				{#if href}
					<a {href} class={TITLE}>{name}</a>
				{:else if (onViewObject || onEditObject) && row.object}
					<button
						type="button"
						class="{TITLE} cursor-pointer text-start"
						onclick={() => (onViewObject ?? onEditObject)?.(row)}
					>
						{name}
					</button>
				{:else}
					<span class="line-clamp-2 leading-snug font-semibold wrap-anywhere">{name}</span>
				{/if}
				{#if timeLabel}
					{#if showMenu && item?.day_index && !continuation}
						<button
							type="button"
							class="badge badge-sm relative z-10 h-auto cursor-pointer bg-base-200 font-medium hover:bg-base-300"
							title={$t('itinerary.edit_placement')}
							onclick={() => onEditPlacement?.(row)}
						>
							{timeLabel}
						</button>
					{:else}
						<span class="badge badge-sm h-auto bg-base-200 font-medium">{timeLabel}</span>
					{/if}
				{/if}
				{#if spanLabel}
					<span class="badge badge-info badge-soft badge-sm h-auto">{spanLabel}</span>
				{/if}
				{#if item?.is_optional}
					<span class="badge badge-outline badge-sm">{$t('itinerary.optional')}</span>
				{/if}
			</div>
			{#if secondary && !continuation}
				<!-- The visit's rating and a note mark ride on this line only, never adding one of their own,
				     and come first so a long address cut off never takes them with it. "Add visit details"
				     in the menu changes them (and the cost, never shown here). -->
				<p class="truncate text-xs text-base-content/70">
					{#if showVisitMeta && visitRating}★ {visitRating}{/if}{#if showVisitMeta && visitNotes}
						<span title={visitNotes} aria-label={$t('adventures.note')} role="img"
							><NoteText class="mx-0.5 inline h-3 w-3 align-[-2px]" /></span
						>{/if}{#if showVisitMeta && (visitRating || visitNotes)}{' · '}{/if}{secondary}
				</p>
			{/if}
			{#if bookedLabel}
				<p class="truncate text-xs text-base-content/70">{bookedLabel}</p>
			{/if}
		</div>
	</div>

	<!-- On phones who went, and picking a date, wrap onto a line under the name. -->
	{#if isLogged || canLog || markAction === 'ask_editor'}
		<div
			class={[
				'flex shrink-0 items-center gap-1',
				visitLine && 'max-sm:order-last max-sm:w-full max-sm:flex-wrap max-sm:justify-end'
			]}
		>
			{#if isLogged}
				<a
					href={`/locations/${row.objectId}#visit-${recordedVisit}`}
					class={[
						'badge gap-1 px-2 font-medium',
						!planned && visitState === 'visited' ? 'badge-success' : 'badge-ghost'
					]}
				>
					{#if planned}
						<CalendarClock class="h-3.5 w-3.5" />
					{:else}
						<CheckCircle class="h-3.5 w-3.5" />
					{/if}
					<span class={[!visitLine && 'max-sm:sr-only']}>{visitLabel}</span>{#if visitOn}<span
							class="font-normal opacity-80">· {visitOn}</span
						>{/if}
				</a>
				{#if hasCompany && travelers.length}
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
				{:else if canLeave && !showMenu}
					<button type="button" class="btn btn-sm btn-ghost" disabled={joining} onclick={askLeave}>
						{#if joining}
							<span class="loading loading-spinner loading-xs"></span>
						{/if}
						{$t(hasCompany ? 'visits.i_wasnt_there' : 'itinerary.mark_not_visited')}
					</button>
				{/if}
			{:else if canLog && askingDate && !hasCompany}
				<form class="flex items-center gap-2" onsubmit={confirmDate}>
					<DateInput
						size="sm"
						class="w-40!"
						bind:value={visitDate}
						min={tripStart ?? undefined}
						max={maxVisitDate}
						clearable={false}
						aria-label={$t('itinerary.visit_date')}
					/>
					<button type="submit" class="btn btn-sm btn-primary" disabled={logging || !visitDate}>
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
						class="btn btn-sm btn-ghost gap-1 max-sm:px-2"
						disabled={logging}
						aria-label={$t('itinerary.log_visit')}
						title={$t('itinerary.log_visit')}
						aria-haspopup={needsPrompt ? 'dialog' : undefined}
						aria-expanded={needsPrompt ? askingDate : undefined}
						aria-controls={askingDate ? popoverId : undefined}
						onclick={handleLogClick}
					>
						{#if logging}
							<span class="loading loading-spinner loading-xs"></span>
						{:else}
							<CheckCircleOutline class="h-5 w-5 sm:h-4 sm:w-4" />
						{/if}
						<span class={[!oneTap && 'max-sm:hidden']}>{$t('itinerary.log_visit')}</span>
					</button>
					{#if oneTap && !askingDate}
						<span class="ms-1 text-xs text-base-content/70">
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
							class="absolute end-0 top-full z-[250] mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-box border border-base-300 bg-base-100 p-3 shadow-lg"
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
								{#if !hasProjectedDate || dateRequired}
									<DateInput
										size="sm"
										bind:value={visitDate}
										min={tripStart ?? undefined}
										max={maxVisitDate}
										clearable={false}
										aria-label={$t('itinerary.visit_date')}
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
										disabled={logging || noTravelers || !visitDate}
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
				<span class="text-xs text-base-content/70">{$t('itinerary.ask_editor_to_mark')}</span>
			{/if}
		</div>
	{/if}

	<div class="ms-auto flex shrink-0 items-center gap-1">
		{#if showMenu && inIdeas && !isLogged}
			<button
				type="button"
				class="btn btn-ghost btn-square btn-sm"
				aria-label={$t('itinerary.add_to_day_label')}
				title={$t('itinerary.add_to_day_label')}
				onclick={() => onEditPlacement?.(row)}
			>
				<CalendarPlus class="h-5 w-5" />
			</button>
		{/if}

		{#if showMenu}
			<Menu label={$t('itinerary.item_actions')}>
				{#snippet trigger()}<DotsHorizontal class="h-5 w-5" />{/snippet}
				{#snippet children({ close })}
					{#snippet action(label: string, run: () => void, danger = false)}
						<li>
							<button
								type="button"
								class={[danger && 'text-error']}
								onclick={() => {
									close();
									run();
								}}
							>
								{label}
							</button>
						</li>
					{/snippet}
					{#if row.object && onEditObject}
						{@render action($t('itinerary.edit_details'), () => onEditObject(row))}
					{/if}
					{#if directionsHref}
						<li>
							<a href={directionsHref} target="_blank" rel="noopener noreferrer">
								{$t('itinerary.directions')}
							</a>
						</li>
					{/if}
					{#if canEditVisit && !planned && !continuation}
						{@render action($t('visits.add_visit_details'), openVisitEditor)}
					{/if}
					{@render action(`${$t('itinerary.edit_placement')}…`, () => onEditPlacement?.(row))}
					{#if !continuation && moveToToday !== null}
						{@render action($t('itinerary.move_to_today'), () => onMoveToDay?.(row, moveToToday))}
					{/if}
					{#if item && row.type === 'location'}
						{@render action($t('itinerary.add_again'), () => onAddAgain?.(row))}
					{/if}
					{#if item && !inIdeas}
						{@render action($t('itinerary.move_to_ideas'), () => onMoveToIdeas?.(row))}
					{/if}
					{#if canLeave}
						{@render action(
							$t(hasCompany ? 'visits.i_wasnt_there' : 'itinerary.mark_not_visited'),
							askLeave
						)}
					{/if}
					{#if onRemove}
						<li class="my-1 h-px bg-base-300" role="separator"></li>
						{@render action(`${$t('adventures.remove')}…`, () => onRemove(row), true)}
					{/if}
				{/snippet}
			</Menu>
		{:else if directionsHref}
			<a
				href={directionsHref}
				target="_blank"
				rel="noopener noreferrer"
				class="btn btn-sm btn-ghost btn-square max-sm:h-11 max-sm:min-h-11 max-sm:w-11"
				aria-label={$t('itinerary.directions')}
				title={$t('itinerary.directions')}
			>
				<Directions class="h-4 w-4" />
			</a>
		{/if}
	</div>

	<!-- Inside the row, so a drag-and-drop list still sees one element per row. -->
	{#if editingVisit}
		<AppDialog
			size="sm"
			icon={Pencil}
			title={$t('visits.add_visit_details')}
			subtitle={name}
			busy={savingVisit}
			onClose={() => (editingVisit = false)}
		>
			<form
				id="{popoverId}-visit"
				class="flex flex-col gap-3"
				onsubmit={(event) => {
					event.preventDefault();
					void saveVisit({
						rating: draftRating,
						notes: draftNotes.trim(),
						cost: draftCost.amount,
						cost_currency: draftCost.currency
					});
				}}
			>
				<VisitDetailsFields
					bind:notes={draftNotes}
					bind:rating={draftRating}
					bind:cost={draftCost}
					disabled={savingVisit}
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
			</form>
			{#snippet footer({ close })}
				<button type="button" class="btn btn-outline" disabled={savingVisit} onclick={close}
					>{$t('adventures.cancel')}</button
				>
				<button
					type="submit"
					form="{popoverId}-visit"
					class="btn btn-primary"
					disabled={savingVisit}
				>
					{#if savingVisit}<span class="loading loading-spinner loading-sm"></span>{/if}
					{$t('notes.save')}
				</button>
			{/snippet}
		</AppDialog>
		{#if managingPhotos && visit}
			<VisitPhotoDialog
				{visit}
				{name}
				onchange={() => onVisitPhotos?.()}
				onClose={() => (managingPhotos = false)}
			/>
		{/if}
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
