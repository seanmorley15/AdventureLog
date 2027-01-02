<script lang="ts">
	import DateInput from '#lib/components/shared/DateInput.svelte';
	import MoveStopsIcon from '~icons/mdi/calendar-arrow-right';
	import DeleteDayIcon from '~icons/mdi/calendar-remove';
	import AppDialog from '#lib/components/shared/AppDialog.svelte';
	import { prefersReducedMotion } from 'svelte/motion';
	import { tick, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { page } from '$app/state';
	import { flip } from 'svelte/animate';
	import type { Attachment } from 'svelte/attachments';
	import type { Component } from 'svelte';
	import {
		dragHandleZone,
		SHADOW_ITEM_MARKER_PROPERTY_NAME,
		type DndEvent
	} from 'svelte-dnd-action';
	import type {
		Activity,
		Checklist,
		Collection,
		CollectionItineraryDay,
		CollectionItineraryItem,
		DayPlanState,
		Location,
		Lodging,
		MovedRecord,
		Note,
		Transportation,
		TripVisit,
		Visit
	} from '#lib/types.js';
	import { addToast, type ToastAction } from '#lib/toasts.js';
	import UnlinkPlaceDialog from './UnlinkPlaceDialog.svelte';
	import RemoveFromPlanDialog from './RemoveFromPlanDialog.svelte';
	import PlanDrawer from './PlanDrawer.svelte';
	import PlaceSearchAdd from './PlaceSearchAdd.svelte';
	import Menu from '#lib/components/shared/Menu.svelte';
	import { readCollection } from '#lib/collections/load.js';
	import { checkoutDay, outOfTimeOrder, sortedByTime } from '#lib/collections/plan-labels.js';
	import LocationDeleteConfirm from '#lib/components/locations/LocationDeleteConfirm.svelte';
	import { dateFormatFromUser, formatDisplayDate } from '#lib/dateFormat.js';
	import { localTimeZone } from '#lib/dateUtils.js';
	import { addedByCollaborator } from '#lib/collection-membership.js';
	import { createEmptyLocation } from '#lib/location-draft.js';
	import {
		addDays,
		canUnlinkPlace,
		dayLink,
		daysBetween,
		errorMessage,
		findObject,
		dayPinColor,
		dayStopNumbers,
		indexedDays,
		initialPlanDay,
		recordedVisitId,
		removeChoices,
		type RemoveChoice,
		recordedVisit,
		keepTripVisit,
		withMarkedVisits,
		initialTravelers,
		travelersToSend,
		tripToday,
		markableToday,
		dateOnly,
		objectsOfType,
		placementType,
		planFingerprint,
		planRequest,
		placementMove,
		spanEndFromRecord,
		spanEndFromVisit,
		type LogVisitResult,
		type VisitDetails,
		type PlacementPayload,
		type PlanObject,
		type PlanObjectType,
		type PlanResponse,
		type PlanRow
	} from '#lib/collections/plan.js';
	import { rememberedPicks, rememberPicks } from '#lib/collections/traveler-picks.svelte.js';
	import { travelerName } from '#lib/travelers.js';
	import DayPlanRow from './DayPlanRow.svelte';
	import TravelerPicker from '#lib/components/locations/TravelerPicker.svelte';
	import DayFileDialog from './DayFileDialog.svelte';
	import DayFileRows from './DayFileRows.svelte';
	import DayPlacementModal from './DayPlacementModal.svelte';
	import type { LinkScope } from './LinkItemsModal.svelte';
	import LocationModal from '#lib/components/locations/LocationModal.svelte';
	import LodgingModal from '#lib/components/lodging/LodgingModal.svelte';
	import TransportationModal, {
		createEmptyTransportation
	} from '#lib/components/transportation/TransportationModal.svelte';
	import NoteViewDialog from '#lib/components/NoteViewDialog.svelte';
	import ChecklistViewDialog from '#lib/components/ChecklistViewDialog.svelte';
	import NoteModal from '#lib/components/NoteModal.svelte';
	import ChecklistModal from '#lib/components/ChecklistModal.svelte';
	import Plus from '~icons/mdi/plus';
	import SortClock from '~icons/mdi/sort-clock-ascending-outline';
	import MapSearch from '~icons/mdi/map-search-outline';
	import LinkVariant from '~icons/mdi/link-variant';
	import MapMarkerOutline from '~icons/mdi/map-marker-outline';
	import BedOutline from '~icons/mdi/bed-outline';
	import CarOutline from '~icons/mdi/car-outline';
	import NoteTextOutline from '~icons/mdi/note-text-outline';
	import NotesIcon from '~icons/mdi/notebook-outline';
	import CheckboxMarkedOutline from '~icons/mdi/checkbox-marked-outline';
	import Hiking from '~icons/mdi/hiking';
	import RunFast from '~icons/mdi/run-fast';
	import ImageMultipleOutline from '~icons/mdi/image-multiple-outline';
	import DotsHorizontal from '~icons/mdi/dots-horizontal';
	import Lightbulb from '~icons/mdi/lightbulb-outline';
	import CalendarEdit from '~icons/mdi/calendar-edit';
	import CalendarArrowRight from '~icons/mdi/calendar-arrow-right';
	import CheckAll from '~icons/mdi/check-all';
	import Close from '~icons/mdi/close';

	import CollectionAbout from './CollectionAbout.svelte';
	import SegmentedControl from '#lib/components/shared/SegmentedControl.svelte';

	interface Props {
		collection: Collection;
		user: any;
		canModify?: boolean;
		/** Read keeps Log visit and hides drag, Add, and reorder. */
		readMode?: boolean;
		/** Someone who can edit switches between editing and viewing here. */
		onReadMode?: (read: boolean) => void;
		selectedDay?: number | null;
		onSelectDay?: (dayIndex: number) => void;
		onHighlightDay?: (dayIndex: number | null) => void;
		onOpenLink?: (scope: LinkScope) => void;
		/** Ideas are listed, not just counted. */
		ideasOpen?: boolean;
		/** Its locations are still being read: one that is not here yet is not missing. */
		locationsPending?: boolean;
	}

	let {
		collection = $bindable(),
		user,
		canModify = false,
		readMode = false,
		onReadMode,
		selectedDay = null,
		onSelectDay,
		onHighlightDay,
		onOpenLink,
		ideasOpen = $bindable(false),
		locationsPending = false
	}: Props = $props();

	const planning = $derived(canModify && !readMode);
	const canSwitch = $derived(canModify && Boolean(onReadMode));

	const FLIP_MS = 150;
	const OBJECT_LISTS: Record<
		PlanObjectType,
		'locations' | 'lodging' | 'transportations' | 'notes' | 'checklists'
	> = {
		location: 'locations',
		lodging: 'lodging',
		transportation: 'transportations',
		note: 'notes',
		checklist: 'checklists'
	};
	const ALL_TYPES: PlanObjectType[] = [
		'location',
		'lodging',
		'transportation',
		'note',
		'checklist'
	];

	const dateFormat = $derived(dateFormatFromUser(user));
	const days = $derived(indexedDays(collection));
	const dayCount = $derived(days.length);
	const anchored = $derived(Boolean(collection.start_date));
	const showTimezone = $derived(anchored && Boolean(collection.timezone));
	// Today where the trip happens, for the Today badge and opening on today (#1346).
	const tripDate = $derived(tripToday(collection.timezone));
	// The last day that can be marked visited: today in the trip's zone or on this device, whichever
	// is later. The device zone goes with each Mark visited, so the server agrees.
	const markableDate = $derived(markableToday(collection.timezone));
	// The Log day date picker: a day that has happened, and within the trip when it has an end.
	const logDayMaxDate = $derived.by(() => {
		const end = dateOnly(collection.end_date);
		return end && end < markableDate ? end : markableDate;
	});

	function toRow(item: CollectionItineraryItem): PlanRow {
		const type = placementType(item);
		const objectId = String(item.object_id);
		return {
			id: String(item.id),
			item,
			type,
			objectId,
			object: findObject(collection, type, objectId)
		};
	}

	function dayZone(dayId: string): string {
		return `day:${dayId}`;
	}

	function byOrder(a: PlanRow, b: PlanRow): number {
		return (a.item?.order ?? 0) - (b.item?.order ?? 0);
	}

	const unplaced = $derived.by(() => {
		const placed = new Set(
			(collection.itinerary ?? []).map((item) => `${placementType(item)}:${item.object_id}`)
		);
		const rows: PlanRow[] = [];
		for (const type of ALL_TYPES) {
			for (const obj of objectsOfType(collection, type)) {
				if (placed.has(`${type}:${obj.id}`)) continue;
				rows.push({
					id: `unplaced-${type}-${obj.id}`,
					item: null,
					type,
					objectId: String(obj.id),
					object: obj
				});
			}
		}
		return rows;
	});

	function buildZones(): Record<string, PlanRow[]> {
		const result: Record<string, PlanRow[]> = { global: [], ideas: [] };
		for (const day of days) result[dayZone(day.id)] = [];
		for (const item of collection.itinerary ?? []) {
			const row = toRow(item);
			const key = item.day ? dayZone(String(item.day)) : null;
			if (item.is_global) result.global.push(row);
			else if (key && result[key]) result[key].push(row);
			else result.ideas.push(row);
		}
		for (const rows of Object.values(result)) rows.sort(byOrder);
		// Things in the collection that are nowhere on the plan are ideas too.
		result.ideas.push(...unplaced);
		return result;
	}

	// Writable derived: drag previews assign to it, and it rebuilds whenever the plan changes.
	let zones = $derived(buildZones());

	/** The numbers on the map's pins, for the rows of the day selected there. */
	const stopNumbers = $derived(
		selectedDay == null ? null : dayStopNumbers(collection, selectedDay)
	);
	function stopNumber(row: PlanRow, dayIndex?: number | null): number | undefined {
		if (row.type !== 'location') return undefined;
		if ((dayIndex ?? row.item?.day_index) !== selectedDay) return undefined;
		return stopNumbers?.get(String(row.objectId));
	}

	const continuing = $derived.by(() => {
		const map = new Map<number, PlanRow[]>();
		const onDays = (collection.itinerary ?? [])
			.filter((item) => item.day_index)
			.sort((a, b) => (a.day_index ?? 0) - (b.day_index ?? 0) || a.order - b.order);
		for (const item of onDays) {
			const row = toRow(item);
			// A stay is also on the day it is checked out of.
			const last = checkoutDay(row.type, row.object, item) ?? item.span_end_index ?? 0;
			for (let index = (item.day_index ?? 0) + 1; index <= last; index++) {
				if (!map.has(index)) map.set(index, []);
				map.get(index)!.push(row);
			}
		}
		return map;
	});

	// Every row the Ideas list shows, with the trails and activities that belong to no day.
	let ideasFileRows = $state(0);
	const ideasTotal = $derived(zones.ideas.length + ideasFileRows);
	const scheduled = $derived((collection.itinerary ?? []).some((item) => item.day_index));
	let notesOpen = $state(false);
	// With nothing on a day yet, the ideas are the plan so far.
	if (untrack(() => !scheduled && zones.ideas.length > 0)) ideasOpen = true;
	const isEmpty = $derived(
		!collection.itinerary?.length && unplaced.length === 0 && !collection.day_trails?.length
	);

	function dayTitle(day: CollectionItineraryDay): string {
		return $t('itinerary.day_n', { values: { n: day.index } });
	}

	function shortDayDate(iso: string): string {
		return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, {
			weekday: 'short',
			month: 'short',
			day: 'numeric'
		});
	}

	let sectionsRoot: HTMLElement | null = $state(null);
	let jumpNav: HTMLElement | null = $state(null);
	let activeSection = $state('ideas');

	/** The pane the plan scrolls in, or null when the whole page does. */
	function nearestScroller(node: HTMLElement): HTMLElement | null {
		let current: HTMLElement | null = node.parentElement;
		while (current && current !== document.body) {
			const overflow = getComputedStyle(current).overflowY;
			if (overflow === 'auto' || overflow === 'scroll') return current;
			current = current.parentElement;
		}
		return null;
	}

	/** Where the page's content starts below the navbar, when the page itself scrolls. */
	function pageTop(): number {
		return Number.parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
	}

	function jumpLabel(id: string): string {
		if (id === 'ideas') return $t('itinerary.ideas');
		if (id === 'global') return $t('itinerary.trip_wide');
		const day = days.find((entry) => String(entry.index) === id);
		if (!day) return id;
		const date = day.date ? formatDisplayDate(day.date, dateFormat) : '';
		return [dayTitle(day), date, day.name].filter(Boolean).join(' · ');
	}

	function revealInRail(id: string) {
		const nav = jumpNav;
		const button = nav?.querySelector(`[data-jump="${id}"]`);
		if (!nav || !(button instanceof HTMLElement)) return;
		const navRect = nav.getBoundingClientRect();
		const buttonRect = button.getBoundingClientRect();
		if (buttonRect.top < navRect.top) nav.scrollTop -= navRect.top - buttonRect.top + 4;
		else if (buttonRect.bottom > navRect.bottom)
			nav.scrollTop += buttonRect.bottom - navRect.bottom + 4;
	}

	let jumpFrame = 0;

	function scrollPlannerTo(scroller: HTMLElement, top: number) {
		cancelAnimationFrame(jumpFrame);
		const start = scroller.scrollTop;
		const distance = top - start;
		if (Math.abs(distance) < 2) {
			scroller.scrollTop = top;
			return;
		}
		const duration = 280;
		const started = performance.now();
		const step = (now: number) => {
			const progress = Math.min(1, (now - started) / duration);
			const eased = 1 - (1 - progress) ** 3;
			scroller.scrollTop = start + distance * eased;
			if (progress < 1) jumpFrame = requestAnimationFrame(step);
		};
		jumpFrame = requestAnimationFrame(step);
	}

	async function jumpTo(id: string) {
		if (id === 'ideas') ideasOpen = true;
		if (id === 'global') notesOpen = true;
		await tick();
		const section = document.getElementById(`plan-section-${id}`);
		const scroller = sectionsRoot ? nearestScroller(sectionsRoot) : null;
		if (!section) return;
		activeSection = id;
		revealInRail(id);
		if (!scroller) {
			section.scrollIntoView({
				behavior: prefersReducedMotion.current ? 'auto' : 'smooth',
				block: 'start'
			});
			return;
		}
		const top =
			section.getBoundingClientRect().top -
			scroller.getBoundingClientRect().top +
			scroller.scrollTop -
			8;
		scrollPlannerTo(scroller, top);
	}

	async function copyDayLink(day: CollectionItineraryDay) {
		try {
			await navigator.clipboard.writeText(dayLink(page.url, day.index ?? 1));
			addToast('success', $t('adventures.link_copied'));
		} catch {
			addToast('error', $t('itinerary.copy_day_link_failed'));
		}
	}

	// Open on the day a link names (?day= or ?date=), or on today during the trip (#1346).
	// Only once: after that the planner scrolls where the user takes it.
	let openedInitialDay = false;
	$effect(() => {
		if (openedInitialDay || !sectionsRoot) return;
		openedInitialDay = true;
		const index = initialPlanDay(days, page.url.searchParams, tripDate);
		if (index != null) requestAnimationFrame(() => jumpTo(String(index)));
	});

	const trackSections: Attachment<HTMLElement> = (node) => {
		sectionsRoot = node;
		let frame = 0;
		const update = () => {
			// Looked up each time: on low screens (a phone turned on its side) the page scrolls.
			const scroller = nearestScroller(node);
			const anchor = (scroller?.getBoundingClientRect().top ?? pageTop()) + 56;
			const sections = node.querySelectorAll<HTMLElement>('[data-plan-section]');
			const atEnd =
				scroller != null && scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 8;
			let current = sections[0]?.dataset.planSection ?? 'ideas';
			if (atEnd && sections.length > 0) {
				current = sections[sections.length - 1].dataset.planSection ?? current;
			} else {
				for (const section of sections) {
					if (section.getBoundingClientRect().top <= anchor) {
						current = section.dataset.planSection ?? current;
					}
				}
			}
			if (current !== activeSection) {
				activeSection = current;
				revealInRail(current);
			}
		};
		const onScroll = () => {
			cancelAnimationFrame(frame);
			frame = requestAnimationFrame(update);
		};
		update();
		// Captured, so it hears the pane and the page alike.
		document.addEventListener('scroll', onScroll, { capture: true, passive: true });
		return () => {
			cancelAnimationFrame(frame);
			if (sectionsRoot === node) sectionsRoot = null;
			document.removeEventListener('scroll', onScroll, { capture: true });
		};
	};

	// Day-rail buttons are 40 px on touch layouts and 32 px beside the map.
	const RAIL_HIT =
		'group relative flex h-10 w-10 shrink-0 items-center justify-center lg:h-8 lg:w-8';
	const RAIL_DOT = 'grid h-7 w-7 place-items-center rounded-full lg:h-6 lg:w-6';

	const fitRail: Attachment<HTMLElement> = (node) => {
		jumpNav = node;
		const scroller = nearestScroller(node);
		const apply = () => {
			const pane = nearestScroller(node)?.clientHeight ?? window.innerHeight - pageTop();
			const height = Math.max(160, pane - 24);
			node.style.maxHeight = `${height}px`;
		};
		apply();
		const observer = new ResizeObserver(apply);
		if (scroller) observer.observe(scroller);
		window.addEventListener('resize', apply);
		return () => {
			observer.disconnect();
			if (jumpNav === node) jumpNav = null;
			window.removeEventListener('resize', apply);
		};
	};

	// ---------------------------------------------------------------- state sync

	function upsertItems(items: CollectionItineraryItem[]) {
		const byId = new Map((collection.itinerary ?? []).map((item) => [String(item.id), item]));
		for (const item of items) byId.set(String(item.id), item);
		collection.itinerary = [...byId.values()];
	}

	function removeItem(id: string) {
		collection.itinerary = (collection.itinerary ?? []).filter((item) => String(item.id) !== id);
	}

	function upsertObject(type: PlanObjectType, obj: PlanObject) {
		const key = OBJECT_LISTS[type];
		const list = [...((collection[key] as PlanObject[] | undefined) ?? [])];
		const index = list.findIndex((existing) => String(existing.id) === String(obj.id));
		let entry: PlanObject = index >= 0 ? ({ ...list[index], ...obj } as PlanObject) : obj;
		if (index >= 0 && type === 'location' && !(obj as Location).visits) {
			(entry as Location).visits = (list[index] as Location).visits ?? [];
		}
		if (type === 'location' && !(obj as Location).trip_visit) {
			// The location API sends no ``trip_visit``: keep the trip's, or read the trip again.
			const kept = keepTripVisit(
				index >= 0 ? (list[index] as Location) : null,
				{ ...(entry as Location), trip_visit: undefined },
				collection.type === 'trip'
			);
			entry = kept.location;
			if (kept.stale) void refetch(false);
		}
		if (index >= 0) list[index] = entry;
		else list.unshift(entry);
		(collection as Record<string, unknown>)[key] = list;
	}

	function mergeUpdatedObjects(objects: (Lodging | Transportation | null)[]) {
		for (const obj of objects) {
			if (!obj) continue;
			upsertObject('check_in' in obj ? 'lodging' : 'transportation', obj);
		}
	}

	function applyItemResponse(
		data: CollectionItineraryItem & { updated_object?: Lodging | Transportation }
	) {
		const { updated_object, ...item } = data;
		upsertItems([item as CollectionItineraryItem]);
		if (updated_object) mergeUpdatedObjects([updated_object]);
	}

	/** Visits just marked or joined, with the trip's visit state the server answered with. */
	function addVisits(
		visits: Visit[],
		tripVisits: Record<string, TripVisit | null | undefined> = {}
	) {
		collection.locations = withMarkedVisits(collection.locations ?? [], visits, tripVisits);
	}

	/**
	 * Swap in a visit as it is now, or drop it (null) when leaving it deleted it. With the location's
	 * ``tripVisit`` from the server it is applied; without, the trip is read again for it.
	 */
	function replaceVisit(visitId: string, next: Visit | null, tripVisit?: TripVisit | null) {
		collection.locations = (collection.locations ?? []).map((location) => {
			if (!(location.visits ?? []).some((visit) => visit.id === visitId)) return location;
			const visits = (location.visits ?? []).flatMap((visit) =>
				visit.id !== visitId ? [visit] : next ? [next] : []
			);
			return {
				...location,
				visits,
				is_visited: visits.some((visit) => visit.you_went),
				...(tripVisit ? { trip_visit: tripVisit } : {})
			};
		});
		if (!next) {
			collection.itinerary = (collection.itinerary ?? []).map((item) =>
				item.logged_visit === visitId ? { ...item, logged_visit: null } : item
			);
		}
		// Someone left or the visit went: who still went on the trip is the server's to say.
		if (tripVisit === undefined) void refetch(false);
	}

	function applyState(state: DayPlanState) {
		collection = {
			...collection,
			start_date: state.collection.start_date,
			end_date: state.collection.end_date,
			timezone: state.collection.timezone,
			day_count: state.collection.day_count,
			itinerary: state.itinerary,
			itinerary_days: state.itinerary_days,
			lodging: state.lodging,
			transportations: state.transportations,
			day_activities: state.day_activities ?? collection.day_activities,
			day_trails: state.day_trails ?? collection.day_trails,
			day_images: state.day_images ?? collection.day_images
		};
	}

	// ---------------------------------------------------------------- requests

	let saving = $state(false);
	let dragging = false;
	let refetching = false;
	let lastFetchAt = Date.now();

	// A refetch asked for while one runs follows it, so it sees what changed meanwhile (a photo
	// whose DELETE landed after the first GET).
	let refetchAgain = false;

	async function refetch(announce: boolean) {
		if (refetching) {
			refetchAgain = true;
			return;
		}
		refetching = true;
		try {
			const planned = collection.itinerary;
			const fresh = await readCollection(collection.id);
			if (!fresh) return;
			// The plan changed while this was read, so it may be out of date already: read again.
			if (collection.itinerary !== planned) {
				refetchAgain = true;
				return;
			}
			lastFetchAt = Date.now();
			if (announce && planFingerprint(fresh) !== planFingerprint(collection)) {
				addToast('info', $t('itinerary.plan_updated_elsewhere'));
			}
			collection = fresh;
		} finally {
			refetching = false;
			if (refetchAgain) {
				refetchAgain = false;
				void refetch(false);
			}
		}
	}

	function handleVisibilityChange() {
		if (document.visibilityState !== 'visible' || dragging || saving) return;
		if (Date.now() - lastFetchAt > 60_000) void refetch(true);
	}

	async function send<T = any>(
		url: string,
		method: 'POST' | 'PATCH' | 'DELETE',
		body?: unknown,
		quiet = false
	): Promise<PlanResponse<T>> {
		saving = true;
		try {
			const res = await planRequest<T>(url, method, body);
			if (res.status === 409) {
				addToast('warning', $t('itinerary.order_conflict'));
				await refetch(false);
			} else if (!res.ok && !quiet) {
				addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
			}
			return res;
		} finally {
			saving = false;
		}
	}

	async function createPlacement(
		type: PlanObjectType,
		objectId: string,
		payload: Partial<PlacementPayload> = {}
	): Promise<CollectionItineraryItem | null> {
		const res = await send(`/api/collections/${collection.id}/itinerary-items/`, 'POST', {
			content_type: type,
			object_id: objectId,
			day_index: payload.day_index ?? null,
			is_global: payload.is_global ?? false,
			// Left out, a booking keeps the length of its own dates.
			...(payload.span_end_index !== undefined && { span_end_index: payload.span_end_index }),
			is_optional: payload.is_optional ?? false,
			start_time: payload.start_time ?? null,
			end_time: payload.end_time ?? null
		});
		if (!res.ok) return null;
		applyItemResponse(res.data);
		return res.data;
	}

	// ---------------------------------------------------------------- drag and drop

	const pendingZones = new Set<string>();
	let flushTimer: ReturnType<typeof setTimeout> | null = null;

	function isShadow(row: PlanRow): boolean {
		return Boolean((row as PlanRow & Record<string, unknown>)[SHADOW_ITEM_MARKER_PROPERTY_NAME]);
	}

	function zoneDayIndex(key: string): number | null {
		if (!key.startsWith('day:')) return null;
		const id = key.slice(4);
		return days.find((day) => String(day.id) === id)?.index ?? null;
	}

	let highlightKey = $state<string | null>(null);

	function handleConsider(key: string, event: CustomEvent<DndEvent<PlanRow>>) {
		dragging = true;
		zones = { ...zones, [key]: event.detail.items };
		if (event.detail.items.some(isShadow)) {
			highlightKey = key;
			onHighlightDay?.(zoneDayIndex(key));
		}
	}

	function handleFinalize(key: string, event: CustomEvent<DndEvent<PlanRow>>) {
		highlightKey = null;
		onHighlightDay?.(null);
		zones = { ...zones, [key]: event.detail.items };
		pendingZones.add(key);
		if (flushTimer) clearTimeout(flushTimer);
		flushTimer = setTimeout(() => {
			flushTimer = null;
			void saveZones();
		}, 0);
	}

	/** Send the order of the zones that changed. False when it was not saved. */
	async function saveZones(): Promise<boolean> {
		// Read before anything is saved: each answer rebuilds the zones.
		const lists = [...pendingZones].map((key) => ({ key, rows: zones[key] ?? [] }));
		pendingZones.clear();
		dragging = false;
		const entries: {
			id: string;
			day_index: number | null;
			is_global: boolean;
			order: number;
			span_end_index?: number | null;
		}[] = [];
		for (const { key, rows } of lists) {
			const dayIndex = zoneDayIndex(key);
			let order = 0;
			for (const row of rows) {
				if (isShadow(row)) continue;
				let id = row.item ? row.id : null;
				// Dragged from Ideas without a stop of its own yet: it gets one on this day.
				if (!id && dayIndex && row.type) {
					const made = await createPlacement(row.type, row.objectId, { day_index: dayIndex });
					if (!made) return false;
					id = String(made.id);
				}
				if (!id) continue;
				// A location newly put on a day takes the length of its visit there, if it has one.
				const fresh = row.type === 'location' && row.object && dayIndex && !row.item?.day_index;
				entries.push({
					id,
					day_index: dayIndex,
					is_global: key === 'global',
					order: order++,
					...(fresh && {
						span_end_index: spanEndFromVisit(row.object as Location, dayIndex, days)
					})
				});
			}
		}
		if (!entries.length) return true;
		const res = await send<{
			items: CollectionItineraryItem[];
			updated_objects: (Lodging | Transportation | null)[];
		}>(`/api/collections/${collection.id}/itinerary/reorder/`, 'POST', { items: entries });
		if (res.ok) {
			upsertItems(res.data.items);
			mergeUpdatedObjects(res.data.updated_objects ?? []);
			followVisits();
		} else if (res.status !== 409) {
			await refetch(false);
		}
		return res.ok;
	}

	/** Put a day's rows in this order. */
	function reorderDay(key: string, rows: PlanRow[]): Promise<boolean> {
		zones = { ...zones, [key]: rows };
		pendingZones.add(key);
		return saveZones();
	}

	async function sortDay(day: CollectionItineraryDay) {
		const key = dayZone(day.id);
		const before = zones[key] ?? [];
		if (!(await reorderDay(key, sortedByTime(before)))) return;
		addToast('success', $t('itinerary.sorted_by_time', { values: { n: day.index } }), undefined, {
			label: $t('collection.undo'),
			run: async () => void (await reorderDay(key, before))
		});
	}

	function zoneOptions(key: string, rows: PlanRow[]) {
		return {
			items: rows,
			flipDurationMs: FLIP_MS,
			type: key === 'global' ? 'global' : 'plan',
			dragDisabled: !planning,
			// A stop for the keyboard only where something can be dropped.
			zoneTabIndex: planning ? 0 : -1,
			delayTouchStart: 250,
			// Where the pointer is, not the middle of the wide row: that is what people aim with.
			useCursorForDetection: true,
			dropTargetStyle: {},
			dropTargetClasses: ['ring-2', 'ring-primary', 'rounded-lg']
		};
	}

	// ---------------------------------------------------------------- rows

	async function logVisit(
		row: PlanRow,
		date?: string,
		travelerUuids?: string[]
	): Promise<LogVisitResult> {
		// A visit needs someone on it; an empty pick is never "just me".
		if (travelerUuids && !travelerUuids.length) return 'error';
		const who = travelersToSend(travelerUuids, currentUserUuid);
		if (!row.item) return markUnplacedVisited(row, date, who);
		const fromIdeas = !row.item.day && !row.item.is_global;
		const res = await send<{
			item: CollectionItineraryItem;
			visit: Visit;
			created: boolean;
			trip_visit: TripVisit | null;
		}>(
			`/api/collections/${collection.id}/itinerary-items/${row.id}/log-visit/`,
			'POST',
			{
				...(date ? { date } : {}),
				...(who ? { traveler_uuids: who } : {}),
				timezone: localTimeZone()
			},
			true
		);
		if (res.ok) {
			upsertItems([res.data.item]);
			addVisits([res.data.visit], { [String(res.data.visit.location)]: res.data.trip_visit });
			addToast(
				'success',
				$t('itinerary.visit_logged'),
				undefined,
				// Marked from Ideas, the stop moved to its day; Undo puts it back.
				undoMark(
					res.data.visit.id,
					res.data.created,
					fromIdeas && res.data.item.day ? { return_to_ideas: String(res.data.item.id) } : {}
				)
			);
			return 'ok';
		}
		if (res.data?.code === 'date_required') return 'date_required';
		if (res.status !== 409) addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
		return 'error';
	}

	/**
	 * Mark a trip location that is not in the plan visited: a visit of this trip on ``date``. In a
	 * dated trip the server also gives it a stop on that day (``placed_item``).
	 */
	async function markUnplacedVisited(
		row: PlanRow,
		date: string | undefined,
		who: string[] | undefined
	): Promise<LogVisitResult> {
		if (!date) return 'date_required';
		const res = await send<
			Visit & { trip_visit: TripVisit | null; placed_item: CollectionItineraryItem | null }
		>(
			'/api/visits/',
			'POST',
			{
				location: row.objectId,
				collection: collection.id,
				start_date: `${date}T00:00:00Z`,
				end_date: `${date}T00:00:00Z`,
				// The server records the trip's zone, or this device's when the day has begun only here.
				device_timezone: localTimeZone(),
				place_on_day: true,
				...(who ? { traveler_uuids: who } : {})
			},
			true
		);
		if (res.ok) {
			const { trip_visit, placed_item, ...visit } = res.data;
			if (placed_item) upsertItems([placed_item]);
			addVisits([visit], { [String(visit.location)]: trip_visit });
			addToast(
				'success',
				$t('itinerary.visit_logged'),
				undefined,
				undoMark(visit.id, true, placed_item ? { placed_item: String(placed_item.id) } : {})
			);
			return 'ok';
		}
		addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
		return 'error';
	}

	/**
	 * Undo on the "Marked visited" toast. Whoever marked a visit may undo it for a minute (the toast
	 * is gone well before), and the e-mails to the people on it wait that long. None for joining a
	 * visit already there, or for a guest link, which the server records as nobody. The server
	 * removes ``placed_item``, the stop the mark placed, and puts ``return_to_ideas``, a stop the
	 * mark moved out of Ideas, back there, all at once.
	 */
	function undoMark(
		visitId: string,
		created: boolean,
		stops: { placed_item?: string; return_to_ideas?: string }
	): ToastAction | undefined {
		if (!created || !currentUserUuid) return undefined;
		return {
			label: $t('collection.undo'),
			run: async () => {
				const res = await send<{
					removed_items: string[];
					items: CollectionItineraryItem[];
					trip_visit: TripVisit | null;
				}>(`/api/visits/${visitId}/undo`, 'POST', stops, true);
				if (res.ok) {
					res.data.removed_items.forEach(removeItem);
					upsertItems(res.data.items);
					replaceVisit(visitId, null, res.data.trip_visit);
					return;
				}
				if (res.status === 409) return;
				addToast(
					'error',
					res.data?.code === 'permission_denied'
						? $t('itinerary.visit_undo_too_late')
						: errorMessage(res.data, $t('itinerary.save_failed'))
				);
			}
		};
	}

	/**
	 * A visited stop's visit moves with it on the server (it keeps to the stop's day): read the
	 * trip's visits again after the plan's days changed.
	 */
	function followVisits() {
		if ((collection.itinerary ?? []).some((item) => item.logged_visit)) void refetch(false);
	}

	/**
	 * A visited row's rating, note or cost. The visit is swapped in from the answer and the trip is
	 * read again (``replaceVisit``), since the location's average rating changes with it.
	 */
	async function updateVisit(visitId: string, fields: VisitDetails): Promise<boolean> {
		const res = await send<Visit>(`/api/visits/${visitId}/`, 'PATCH', fields, true);
		if (res.ok) {
			replaceVisit(visitId, res.data);
			return true;
		}
		if (res.status !== 409) {
			addToast('error', errorMessage(res.data, $t('adventures.visit_update_failed')));
		}
		return false;
	}

	/** "I was there too": add the current user to a stop that is already logged. */
	async function joinVisit(visitId: string): Promise<boolean> {
		const res = await send<Visit & { trip_visit: TripVisit | null }>(
			`/api/visits/${visitId}/join`,
			'POST',
			undefined,
			true
		);
		if (res.ok) {
			const { trip_visit, ...visit } = res.data;
			addVisits([visit], { [String(visit.location)]: trip_visit });
			// A visit with no trip of its own counts here by its dates: the trip says who went.
			if (!trip_visit) void refetch(false);
			return true;
		}
		addToast('error', errorMessage(res.data, $t('visits.join_failed')));
		return false;
	}

	/** "I wasn't there": take the current user off a logged stop's visit (deleting it when alone). */
	async function leaveVisit(visitId: string): Promise<boolean> {
		const res = await send<Visit>(`/api/visits/${visitId}/leave/`, 'POST', undefined, true);
		if (res.status === 204) {
			replaceVisit(visitId, null);
			addToast('success', $t('notifications.removed'));
			return true;
		}
		if (res.ok) {
			replaceVisit(visitId, res.data);
			addToast('success', $t('visits.removed_you'));
			return true;
		}
		addToast('error', errorMessage(res.data, $t('visits.leave_failed')));
		return false;
	}

	/** Move a stop to Ideas, with Undo back to its day and place. */
	async function moveToIdeas(row: PlanRow) {
		const item = row.item;
		if (!item) return;
		const url = `/api/collections/${collection.id}/itinerary-items/${item.id}/`;
		const res = await send(url, 'PATCH', { day_index: null, is_global: false });
		if (!res.ok) return;
		applyItemResponse(res.data);
		if (item.logged_visit) followVisits();
		addToast('success', $t('itinerary.moved_to_ideas'), undefined, {
			label: $t('collection.undo'),
			run: async () => {
				const back = await send(url, 'PATCH', {
					day_index: item.day_index,
					is_global: item.is_global,
					...(item.span_end_index ? { span_end_index: item.span_end_index } : {}),
					order: item.order
				});
				if (!back.ok) return;
				applyItemResponse(back.data);
				await refetch(false);
			}
		});
	}

	// ---------------------------------------------------------------- removing

	/** The row "Remove…" was chosen for, while the dialog asks how far it should go. */
	let removing = $state<PlanRow | null>(null);

	/** Other days this row's object is planned on. */
	function otherStops(row: PlanRow): CollectionItineraryItem[] {
		return (collection.itinerary ?? []).filter(
			(item) =>
				String(item.id) !== row.id &&
				String(item.object_id) === row.objectId &&
				placementType(item) === row.type &&
				item.day_index &&
				item.day_index !== row.item?.day_index
		);
	}

	function askRemove(row: PlanRow) {
		const choices = removeChoices(collection, row, currentUserUuid);
		// Nothing planned is lost by taking an idea out, and Undo brings it back.
		if (choices.length === 1 && choices[0] === 'collection') unlinking = row;
		else removing = row;
	}

	async function remove(row: PlanRow, choice: RemoveChoice, deleteVisit: boolean) {
		if (choice === 'day') await deletePlacement(row, deleteVisit);
		else if (choice === 'collection') unlinking = row;
		else if (row.type === 'location') deletingLocation = row;
		else await deleteObject(row);
		removing = null;
	}

	/** Delete a stay, journey, note or checklist for good. The dialog asked. */
	async function deleteObject(row: PlanRow) {
		if (!row.type || row.type === 'location') return;
		const list = OBJECT_LISTS[row.type];
		const path = row.type === 'lodging' ? 'lodgings' : list;
		const res = await send(`/api/${path}/${row.objectId}/`, 'DELETE');
		if (!res.ok) return;
		collection = {
			...collection,
			[list]: ((collection[list] as PlanObject[] | undefined) ?? []).filter(
				(entry) => String(entry.id) !== row.objectId
			),
			itinerary: (collection.itinerary ?? []).filter(
				(item) => String(item.object_id) !== row.objectId
			)
		};
	}

	async function deletePlacement(row: PlanRow, deleteVisit: boolean) {
		const visitId = row.item?.logged_visit ?? null;
		const query = deleteVisit ? '?confirm_delete_visits=true' : '';
		const res = await send(
			`/api/collections/${collection.id}/itinerary-items/${row.id}/${query}`,
			'DELETE'
		);
		if (!res.ok) return;
		removeItem(row.id);
		if (deleteVisit && visitId) replaceVisit(visitId, null);
		const item = row.item;
		addToast(
			'success',
			$t('itinerary.removed_from_day', { values: { n: item?.day_index ?? 1 } }),
			undefined,
			// A new stop would not have the visit, so a visited one has no Undo.
			visitId || !item || !row.type
				? undefined
				: { label: $t('collection.undo'), run: async () => void (await placeAgain(row)) }
		);
	}

	/** A stop like the one that was removed, on the same day unless another is given. */
	function placeAgain(row: PlanRow, dayIndex = row.item?.day_index ?? null) {
		const item = row.item!;
		return createPlacement(row.type!, row.objectId, {
			day_index: dayIndex,
			...(item.span_end_index ? { span_end_index: item.span_end_index } : {}),
			is_optional: item.is_optional,
			start_time: item.start_time,
			end_time: item.end_time
		});
	}

	// The place being taken out of the trip. The dialog asks who that affects first.
	let unlinking = $state<PlanRow | null>(null);

	// The place being deleted for good (its owner or the collaborator who added it).
	let deletingLocation = $state<PlanRow | null>(null);

	/** Take a deleted place off this page: its stops go with it. The confirm said so. */
	function dropLocation(row: PlanRow) {
		collection = {
			...collection,
			locations: (collection.locations ?? []).filter(
				(item) => String(item.id) !== String(row.objectId)
			),
			itinerary: (collection.itinerary ?? []).filter(
				(item) => String(item.object_id) !== String(row.objectId)
			)
		};
	}

	function unlinked(row: PlanRow, undo?: ToastAction) {
		collection = {
			...collection,
			locations: (collection.locations ?? []).filter(
				(item) => String(item.id) !== String(row.objectId)
			),
			itinerary: (collection.itinerary ?? []).filter(
				(item) => String(item.object_id) !== String(row.objectId)
			)
		};
		addToast('success', $t('adventures.collection_remove_location_success'), undefined, undo);
	}

	/** Undo put the location back in the trip (its day stops are not restored: it returns unplaced). */
	function relinked(row: PlanRow) {
		const location = row.object as Location | null;
		if (!location) return;
		const present = (collection.locations ?? []).some(
			(item) => String(item.id) === String(location.id)
		);
		if (present) return;
		collection = { ...collection, locations: [...(collection.locations ?? []), location] };
	}

	let placementEdit = $state<{
		mode: 'edit' | 'add';
		row: PlanRow;
		dayIndex: number | null;
	} | null>(null);

	async function savePlacement(payload: PlacementPayload): Promise<boolean> {
		const target = placementEdit;
		if (!target?.row.type) return false;
		if (target.mode === 'add') {
			return Boolean(await createPlacement(target.row.type, target.row.objectId, payload));
		}
		const item = target.row.item;
		if (!item) return false;
		// A dated booking's chosen end is compared with its own end, not the clipped plan span;
		// in a trip with no start date, with the span the user chose.
		const tripDated = days.some((day) => Boolean(day.date));
		const body: Record<string, unknown> = {
			...placementMove(target.row, item, payload, tripDated)
		};
		if (payload.is_optional !== Boolean(item.is_optional)) body.is_optional = payload.is_optional;
		if ((payload.start_time ?? '') !== (item.start_time ?? '').slice(0, 5))
			body.start_time = payload.start_time;
		if ((payload.end_time ?? '') !== (item.end_time ?? '').slice(0, 5))
			body.end_time = payload.end_time;
		if (!Object.keys(body).length) return true;
		const res = await send(
			`/api/collections/${collection.id}/itinerary-items/${item.id}/`,
			'PATCH',
			body
		);
		if (res.ok) {
			applyItemResponse(res.data);
			if (item.logged_visit) followVisits();
			// The server renumbers the whole day for a chosen position; read it back.
			if (body.order !== undefined) await refetch(false);
		}
		return res.ok;
	}

	/** "Move to today": a missed past stop goes to today's day, keeping its time and length. */
	async function moveToDay(row: PlanRow, dayIndex: number) {
		const item = row.item;
		if (!item) return;
		const tripDated = days.some((day) => Boolean(day.date));
		const body = placementMove(
			row,
			item,
			{ day_index: dayIndex, is_global: false, span_end_index: undefined },
			tripDated
		);
		if (!body) return;
		const res = await send(
			`/api/collections/${collection.id}/itinerary-items/${item.id}/`,
			'PATCH',
			body
		);
		if (res.ok) applyItemResponse(res.data);
	}

	// ---------------------------------------------------------------- day actions

	type DestinationPrompt =
		| { kind: 'delete'; day: CollectionItineraryDay; count: number }
		| {
				kind: 'duration';
				body: Record<string, unknown>;
				dayIndexes: number[];
				keep: number;
				removed: number;
		  };

	let destinationPrompt = $state<DestinationPrompt | null>(null);
	let destinationChoice = $state('ideas');

	/** Where each day-plan change goes: `days/...` act on one day, the rest on the whole plan. */
	function dayActionRequest(
		action: string,
		body: Record<string, unknown>
	): [string, 'POST' | 'DELETE', Record<string, unknown> | undefined] {
		const base = `/api/collections/${collection.id}`;
		const { day, ...rest } = body;
		switch (action) {
			case 'days/insert':
				return [`${base}/days/`, 'POST', rest];
			case 'days/duplicate':
				return [`${base}/days/${day}/duplicate/`, 'POST', rest];
			case 'days/move':
				return [`${base}/days/${day}/move/`, 'POST', rest];
			case 'days/delete': {
				const query = new URLSearchParams(rest as Record<string, string>).toString();
				return [`${base}/days/${day}/${query ? `?${query}` : ''}`, 'DELETE', undefined];
			}
			default:
				return [`${base}/itinerary/${action}/`, 'POST', rest];
		}
	}

	async function dayAction(action: string, body: Record<string, unknown>, quiet = false) {
		const [url, method, payload] = dayActionRequest(action, body);
		const res = await send<DayPlanState>(url, method, payload, quiet);
		if (res.ok) {
			applyState(res.data);
			followVisits();
		}
		return res;
	}

	/**
	 * Say what a day change did, and which bookings and visits it moved: up to three names, then
	 * "+N more". `undo` runs the inverse change (delete the new day, move it back, shift back).
	 */
	function reportChange(done: string, moved: MovedRecord[] | undefined, undo?: () => unknown) {
		const message = [done, movedText(moved)].filter(Boolean).join('. ');
		if (!message) return;
		const action = undo
			? { label: $t('collection.undo'), run: async () => void (await undo()) }
			: undefined;
		addToast(done ? 'success' : 'info', message, undefined, action);
	}

	function movedText(moved: MovedRecord[] | undefined): string {
		if (!moved?.length) return '';
		const names = moved
			.slice(0, 3)
			.map((record) => record.name)
			.join(', ');
		const more = moved.length - 3;
		return more > 0
			? $t('itinerary.moved_records_more', { values: { names, count: more } })
			: $t('itinerary.moved_records', { values: { names } });
	}

	/** Run a day change and say what it moved; the inverse of an Undo offers no Undo itself. */
	async function dayChange(action: string, body: Record<string, unknown>) {
		const res = await dayAction(action, body);
		if (res.ok) reportChange('', res.data.moved);
		return res;
	}

	/** A new day, empty or a copy: say where the trip ends now, offer Undo, and show it. */
	async function addDay(action: 'days/insert' | 'days/duplicate', body: Record<string, unknown>) {
		const res = await dayAction(action, body);
		if (!res.ok) return;
		const newDay = res.data.day;
		reportChange(
			collection.end_date
				? $t('itinerary.day_added_until', { values: { date: shortDayDate(collection.end_date) } })
				: $t('itinerary.day_added'),
			res.data.moved,
			async () => {
				const added = days.find((day) => day.id === newDay);
				if (added) await deleteDay(added, 'ideas', false);
			}
		);
		const added = days.find((day) => day.id === newDay);
		if (added) void jumpTo(String(added.index));
	}

	function insertDay(position?: number) {
		return addDay('days/insert', position ? { position } : {});
	}

	async function moveDay(day: CollectionItineraryDay, position: number) {
		const from = day.index;
		const res = await dayAction('days/move', { day: day.id, position });
		if (!res.ok) return;
		reportChange(
			'',
			res.data.moved,
			from ? () => dayChange('days/move', { day: day.id, position: from }) : undefined
		);
	}

	/** Stops of a day that are on another day too. They go with the day; the others need a new place. */
	function copiesOn(day: CollectionItineraryDay): PlanRow[] {
		return (zones[dayZone(day.id)] ?? []).filter(
			(row) =>
				row.item &&
				!row.item.logged_visit &&
				!((row.item.span_end_index ?? 0) > (day.index ?? 0)) &&
				otherStops(row).length > 0
		);
	}

	/** Trails, activities and photos that belong to the day itself. */
	function dayFileCount(day: CollectionItineraryDay): number {
		const own = [...(collection.day_activities ?? []), ...(collection.day_trails ?? [])];
		return (
			own.filter((file) => file.day === day.id).length +
			(collection.day_images ?? []).filter((image) => image.object_id === day.id).length
		);
	}

	/** A day with something to lose asks first; an empty, unnamed one goes at once, with Undo. */
	function requestDeleteDay(day: CollectionItineraryDay) {
		const rows = zones[dayZone(day.id)] ?? [];
		// A stay or journey that starts here moves on to the next day by itself.
		const staying = rows.filter((row) => !((row.item?.span_end_index ?? 0) > (day.index ?? 0)));
		const count = staying.length - copiesOn(day).length + dayFileCount(day);
		if (count > 0 || rows.length > 0 || day.name?.trim() || day.description?.trim()) {
			destinationChoice = 'ideas';
			destinationPrompt = { kind: 'delete', day, count: Math.max(count, 0) };
		} else void deleteDay(day);
	}

	/**
	 * How to bring a deleted day back, or undefined when that would not restore it: files, visits
	 * and stays across the day do not come back with their stops.
	 */
	function dayUndo(day: CollectionItineraryDay): (() => Promise<void>) | undefined {
		const index = day.index ?? 1;
		const rows = zones[dayZone(day.id)] ?? [];
		const copies = new Set(copiesOn(day).map((row) => row.id));
		const across = (continuing.get(index) ?? []).some(
			(row) => (row.item?.span_end_index ?? 0) >= index
		);
		if (
			across ||
			dayFileCount(day) > 0 ||
			rows.some((row) => row.item?.logged_visit || row.item?.span_end_index)
		)
			return undefined;
		return async () => {
			const res = await dayAction('days/insert', {
				position: index,
				name: day.name,
				description: day.description
			});
			if (!res.ok || !rows.length) return;
			const items = [];
			for (const [order, row] of rows.entries()) {
				const id = copies.has(row.id) ? (await placeAgain(row, index))?.id : row.id;
				if (id) items.push({ id: String(id), day_index: index, is_global: false, order });
			}
			await send(`/api/collections/${collection.id}/itinerary/reorder/`, 'POST', { items });
			await refetch(false);
		};
	}

	/** Delete a day; its stops go to `destination` ("ideas" or a day's id). True when it is done. */
	async function deleteDay(
		day: CollectionItineraryDay,
		destination?: string,
		announce = true
	): Promise<boolean> {
		const undo = announce ? dayUndo(day) : undefined;
		for (const copy of copiesOn(day)) {
			const res = await send(
				`/api/collections/${collection.id}/itinerary-items/${copy.id}/`,
				'DELETE'
			);
			if (!res.ok) return false;
			removeItem(copy.id);
		}
		const res = await dayAction(
			'days/delete',
			{ day: day.id, ...(destination ? destinationOf(destination) : {}) },
			true
		);
		if (res.ok) {
			if (announce) {
				reportChange(
					$t('itinerary.day_deleted', { values: { n: day.index } }),
					res.data.moved,
					undo
				);
			}
			return true;
		}
		if (res.data?.code === 'destination_required') {
			destinationChoice = 'ideas';
			destinationPrompt = { kind: 'delete', day, count: res.data.item_count ?? 0 };
		} else if (res.status !== 409) {
			addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
		}
		return false;
	}

	function destinationOf(choice: string): Record<string, unknown> {
		return choice === 'ideas'
			? { destination: 'ideas' }
			: { destination: 'day', target_day: choice };
	}

	const destinationDays = $derived.by(() => {
		const prompt = destinationPrompt;
		if (!prompt) return [];
		if (prompt.kind === 'delete') return days.filter((day) => day.id !== prompt.day.id);
		return days.filter((day) => (day.index ?? 0) <= prompt.keep);
	});

	async function resolveDestination(event: SubmitEvent) {
		event.preventDefault();
		const prompt = destinationPrompt;
		if (!prompt) return;
		if (prompt.kind === 'delete') {
			if (await deleteDay(prompt.day, destinationChoice)) destinationPrompt = null;
			return;
		}
		const res = await dayAction('duration', {
			...prompt.body,
			...destinationOf(destinationChoice)
		});
		if (res.ok) {
			destinationPrompt = null;
			editingDuration = false;
			reportChange('', res.data.moved);
		}
	}

	let editingDuration = $state(false);
	let durationCount = $state(1);
	let durationStart = $state('');

	function openDuration() {
		durationCount = dayCount;
		durationStart = collection.start_date ?? '';
		shiftingDates = false;
		editingDuration = true;
	}

	// Shift moves the anchor by whole days. Indexes and clock faces stay on the server.
	let shiftingDates = $state(false);
	let shiftDays = $state(0);
	let shiftStart = $state('');

	function openShift() {
		shiftDays = 0;
		shiftStart = collection.start_date ?? '';
		editingDuration = false;
		shiftingDates = true;
	}

	function setShiftDays(value: number) {
		shiftDays = Number.isFinite(value) ? Math.trunc(value) : 0;
		if (collection.start_date) shiftStart = addDays(collection.start_date, shiftDays);
	}

	function setShiftStart(value: string) {
		shiftStart = value;
		shiftDays = daysBetween(collection.start_date, value);
	}

	async function applyShift(event: SubmitEvent) {
		event.preventDefault();
		if (!shiftDays) {
			shiftingDates = false;
			return;
		}
		const shifted = shiftDays;
		const res = await dayAction('shift', { days: shifted }, true);
		if (res.ok) {
			shiftingDates = false;
			reportChange('', res.data.moved, () => dayChange('shift', { days: -shifted }));
		} else if (res.status !== 409) {
			addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
		}
	}

	async function applyDuration(event: SubmitEvent) {
		event.preventDefault();
		if (durationCount < 1) {
			addToast('error', $t('collection.day_count_required'));
			return;
		}
		const body: Record<string, unknown> = { day_count: durationCount };
		const nextStart = durationStart || null;
		if (nextStart !== (collection.start_date ?? null)) {
			// The trip keeps its own zone, or none (Q24): a new start date never sets one.
			body.start_date = nextStart;
		}
		const res = await dayAction('duration', body, true);
		if (res.ok) {
			editingDuration = false;
			reportChange('', res.data.moved);
		} else if (res.data?.code === 'destination_required') {
			destinationChoice = 'ideas';
			destinationPrompt = {
				kind: 'duration',
				body,
				dayIndexes: res.data.day_indexes ?? [],
				keep: durationCount,
				removed: Math.max(dayCount - durationCount, 0)
			};
		} else if (res.status !== 409) {
			addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
		}
	}

	async function saveDayField(
		day: CollectionItineraryDay,
		field: 'name' | 'description',
		value: string
	) {
		const next = value.trim() || null;
		if (next === (day[field] ?? null)) return;
		const res = await send<CollectionItineraryDay>(
			`/api/collections/${collection.id}/days/${day.id}/`,
			'PATCH',
			{
				[field]: next
			}
		);
		if (res.ok) {
			collection.itinerary_days = (collection.itinerary_days ?? []).map((existing) =>
				existing.id === day.id ? res.data : existing
			);
		}
	}

	let openDayFields = $state<Record<string, boolean>>({});

	function dayFieldKey(dayId: string, field: 'name' | 'description') {
		return `${dayId}:${field}`;
	}

	function dayFieldEditing(day: CollectionItineraryDay, field: 'name' | 'description') {
		return Boolean(openDayFields[dayFieldKey(day.id, field)]);
	}

	function openDayField(dayId: string, field: 'name' | 'description') {
		openDayFields[dayFieldKey(dayId, field)] = true;
	}

	function commitDayField(
		day: CollectionItineraryDay,
		field: 'name' | 'description',
		value: string
	) {
		delete openDayFields[dayFieldKey(day.id, field)];
		saveDayField(day, field, value);
	}

	const focusField: Attachment<HTMLElement> = (node) => {
		node.focus();
	};

	// ---------------------------------------------------------------- log day

	let logDayPromptFor = $state<string | null>(null);
	let logDayDate = $state(markableToday(collection.timezone));
	let loggingDay = $state<string | null>(null);
	let logDayTravelers = $state<string[]>([]);
	/** The server wanted a date even though the trip seemed to have one. */
	let logDayDateRequired = $state(false);

	const collaborators = $derived(collection.collaborators ?? []);
	const currentUserUuid = $derived<string | null>(
		user?.uuid ?? collaborators.find((person) => person.is_current_user)?.uuid ?? null
	);
	const hasCompany = $derived(collaborators.some((person) => person.uuid !== currentUserUuid));
	// The people picked last time on this trip: Log day then logs with them in one tap.
	const rememberedDayPicks = $derived(
		hasCompany
			? rememberedPicks(
					collection.id,
					collaborators.map((person) => person.uuid),
					currentUserUuid
				)
			: []
	);
	const oneTapDay = $derived(anchored && rememberedDayPicks.length > 0);
	const rememberedDayNames = $derived(
		rememberedDayPicks
			.map((uuid) => {
				if (uuid === currentUserUuid) return $t('itinerary.you_lowercase');
				const person = collaborators.find((entry) => entry.uuid === uuid);
				return person ? travelerName(person) : null;
			})
			.filter(Boolean)
			.join(', ')
	);

	/** Open the day's prompt with ``keep`` checked, or else the last picks that are still on the trip. */
	function askLogDay(day: CollectionItineraryDay, dateRequired = false, keep?: string[]) {
		logDayDateRequired = dateRequired;
		logDayTravelers = initialTravelers(
			collection.id,
			collaborators.map((person) => person.uuid),
			currentUserUuid,
			keep
		);
		logDayPromptFor = day.id;
	}

	function locationStops(day: CollectionItineraryDay) {
		return (collection.itinerary ?? []).filter((item) => {
			if (placementType(item) !== 'location') return false;
			if (item.day === day.id) return true;
			return Boolean(
				item.day_index &&
				item.span_end_index &&
				day.index &&
				item.day_index <= day.index &&
				day.index <= item.span_end_index
			);
		});
	}

	function loggableCount(day: CollectionItineraryDay): number {
		// A day still to come has nothing to mark visited yet.
		if (day.date && day.date.slice(0, 10) > markableDate) return 0;
		const unloggedStops = (zones[dayZone(day.id)] ?? []).filter(
			(row) =>
				row.type === 'location' &&
				row.item &&
				!row.item.is_optional &&
				!recordedVisitId(collection, row.item)
		).length;
		const stops = locationStops(day);
		const unloggedActivities = stops.length
			? (collection.day_activities ?? []).filter(
					(activity) => activity.day === day.id && !activity.promoted_activity
				).length
			: 0;
		return unloggedStops + unloggedActivities;
	}

	async function logDay(day: CollectionItineraryDay, date?: string, travelerUuids?: string[]) {
		// A visit needs someone on it.
		if (travelerUuids && !travelerUuids.length) return;
		// One tap: the same people as last time ("Change" next to Log day opens the picker).
		if (hasCompany && !travelerUuids && oneTapDay) travelerUuids = [...rememberedDayPicks];
		if ((!anchored && !date) || (hasCompany && !travelerUuids)) {
			askLogDay(day);
			return;
		}
		loggingDay = day.id;
		const who = travelersToSend(travelerUuids, currentUserUuid);
		try {
			const res = await send<{
				items: CollectionItineraryItem[];
				visits: Visit[];
				trip_visits: Record<string, TripVisit>;
				day_activities?: Collection['day_activities'];
				activities_need_stop?: string[];
			}>(
				`/api/collections/${collection.id}/days/${day.id}/log-visit/`,
				'POST',
				{
					...(date ? { date } : {}),
					...(who ? { traveler_uuids: who } : {}),
					timezone: localTimeZone()
				},
				true
			);
			if (res.ok) {
				if (travelerUuids) rememberPicks(collection.id, currentUserUuid, travelerUuids);
				upsertItems(res.data.items);
				addVisits(res.data.visits, res.data.trip_visits);
				if (res.data.day_activities) collection.day_activities = res.data.day_activities;
				logDayPromptFor = null;
				logDayDateRequired = false;
				if (res.data.activities_need_stop?.length) {
					addToast('info', $t('itinerary.activity_needs_stop'));
				}
				addToast(
					'success',
					res.data.visits.length
						? $t('itinerary.day_logged', { values: { count: res.data.visits.length } })
						: $t('itinerary.nothing_to_log')
				);
			} else if (res.data?.code === 'date_required') {
				// Ask for the date, keeping who they just checked.
				askLogDay(day, true, travelerUuids);
			} else if (res.status !== 409) {
				addToast('error', errorMessage(res.data, $t('itinerary.save_failed')));
			}
		} finally {
			loggingDay = null;
		}
	}

	// ---------------------------------------------------------------- object modals

	type CreateTarget = { dayIndex: number | null; isGlobal: boolean };
	let fileDialog = $state<{
		kind: 'trail' | 'activity' | 'photos';
		day: CollectionItineraryDay;
		/** The saved activity being edited. */
		activity?: Activity;
	} | null>(null);

	function openFile(kind: 'trail' | 'activity' | 'photos', dayIndex: number | null) {
		const day = days.find((entry) => entry.index === dayIndex);
		if (day) fileDialog = { kind, day };
	}

	let openModal = $state<PlanObjectType | null>(null);
	let createTarget = $state<CreateTarget | null>(null);
	let locationToEdit = $state<Location | null>(null);
	let lodgingToEdit = $state<Lodging | null>(null);
	let transportationToEdit = $state<Transportation | null>(null);
	let noteToEdit = $state<Note | null>(null);
	let checklistToEdit = $state<Checklist | null>(null);
	let viewing = $state<{ type: 'note' | 'checklist'; row: PlanRow } | null>(null);
	let locationDraft = $state(createEmptyLocation());
	let lodgingDraft = $state<Lodging | null>(null);
	let transportationDraft = $state<Transportation>(createEmptyTransportation());
	const placedFromModal = new Set<string>();

	const FIRST_STEPS = [
		{ type: 'lodging', label: 'adventures.lodging', icon: BedOutline },
		{ type: 'transportation', label: 'adventures.transportation', icon: CarOutline }
	] as const;

	const createDate = $derived.by(() => {
		const index = createTarget?.dayIndex;
		if (!index) return null;
		return days.find((day) => day.index === index)?.date ?? null;
	});

	/** Open the list something is about to be added to, so it is seen arriving. */
	function revealTarget(target: CreateTarget) {
		if (target.isGlobal) notesOpen = true;
		else if (!target.dayIndex) ideasOpen = true;
	}

	function startCreate(type: PlanObjectType, target: CreateTarget) {
		revealTarget(target);
		createTarget = target;
		locationToEdit = null;
		lodgingToEdit = null;
		transportationToEdit = null;
		noteToEdit = null;
		checklistToEdit = null;
		locationDraft = createEmptyLocation();
		lodgingDraft = null;
		transportationDraft = createEmptyTransportation();
		openModal = type;
	}

	function viewObject(row: PlanRow) {
		if (row.type === 'note' || row.type === 'checklist') {
			if (row.object) viewing = { type: row.type, row };
		} else {
			editObject(row);
		}
	}

	function editObject(row: PlanRow) {
		if (!row.object || !row.type) return;
		createTarget = null;
		if (row.type === 'location') {
			locationToEdit = row.object as Location;
			locationDraft = createEmptyLocation();
		} else if (row.type === 'lodging') {
			lodgingToEdit = row.object as Lodging;
			lodgingDraft = null;
		} else if (row.type === 'transportation') {
			transportationToEdit = row.object as Transportation;
			transportationDraft = createEmptyTransportation();
		} else if (row.type === 'note') {
			noteToEdit = row.object as Note;
		} else {
			checklistToEdit = row.object as Checklist;
		}
		openModal = row.type;
	}

	async function placeCreated(type: PlanObjectType, record: PlanObject) {
		const target = createTarget;
		const id = String(record.id);
		if (!target || placedFromModal.has(id)) return;
		placedFromModal.add(id);
		const span = !target.dayIndex
			? null
			: type === 'location'
				? spanEndFromVisit(record as Location, target.dayIndex, days)
				: spanEndFromRecord(type, record, target.dayIndex);
		await createPlacement(type, id, {
			day_index: target.dayIndex,
			is_global: target.isGlobal,
			span_end_index: span
		});
	}

	function finishModal() {
		openModal = null;
		createTarget = null;
		locationToEdit = null;
		lodgingToEdit = null;
		transportationToEdit = null;
		noteToEdit = null;
		checklistToEdit = null;
	}

	async function closeLocationModal() {
		const saved = locationDraft?.id ? ($state.snapshot(locationDraft) as Location) : null;
		const creating = !locationToEdit;
		if (saved) {
			upsertObject('location', saved);
			if (creating) await placeCreated('location', saved);
		}
		finishModal();
	}

	function handleQuickAdd(
		type: 'location' | 'lodging',
		event: CustomEvent<{ location: PlanObject; itineraryItem?: CollectionItineraryItem | null }>
	) {
		const record = event.detail?.location;
		if (!record) return;
		upsertObject(type, record);
		if (event.detail.itineraryItem) {
			upsertItems([event.detail.itineraryItem]);
			placedFromModal.add(String(record.id));
		}
	}

	async function closeLodgingModal() {
		const saved = lodgingDraft?.id ? ($state.snapshot(lodgingDraft) as Lodging) : null;
		const creating = !lodgingToEdit;
		if (saved) {
			upsertObject('lodging', saved);
			if (creating) await placeCreated('lodging', saved);
		}
		finishModal();
	}

	async function closeTransportationModal() {
		const saved = transportationDraft?.id
			? ($state.snapshot(transportationDraft) as Transportation)
			: null;
		const creating = !transportationToEdit;
		if (saved) {
			upsertObject('transportation', saved);
			if (creating) await placeCreated('transportation', saved);
		}
		finishModal();
	}

	async function handleNoteSaved(
		type: 'note' | 'checklist',
		record: Note | Checklist,
		created: boolean
	) {
		upsertObject(type, record);
		if (created) await placeCreated(type, record);
		finishModal();
	}
</script>

<svelte:document onvisibilitychange={handleVisibilityChange} />

{#snippet menuItem(label: string, run: () => void, close: () => void, Icon?: Component<any>)}
	<li>
		<button
			type="button"
			onclick={() => {
				close();
				run();
			}}
		>
			{#if Icon}<Icon class="h-4 w-4 opacity-70" />{/if}
			{label}
		</button>
	</li>
{/snippet}

{#snippet addMenu(target: CreateTarget)}
	{@const create = (type: PlanObjectType) => () => startCreate(type, target)}
	<Menu
		label={$t('adventures.add')}
		triggerClass={['btn btn-sm btn-square', target.dayIndex ? 'btn-outline' : 'btn-ghost'].join(
			' '
		)}
	>
		{#snippet trigger()}<Plus class="h-5 w-5" />{/snippet}
		{#snippet children({ close })}
			{@render menuItem(
				$t('itinerary.add_existing'),
				() => {
					revealTarget(target);
					onOpenLink?.(
						target.isGlobal
							? { kind: 'global' }
							: target.dayIndex
								? { kind: 'day', index: target.dayIndex }
								: { kind: 'ideas' }
					);
				},
				close,
				LinkVariant
			)}
			<li class="menu-title pt-2">{$t('collection.create_new')}</li>
			{#if !target.isGlobal}
				{@render menuItem($t('adventures.location'), create('location'), close, MapMarkerOutline)}
				{@render menuItem($t('adventures.lodging'), create('lodging'), close, BedOutline)}
				{@render menuItem(
					$t('adventures.transportation'),
					create('transportation'),
					close,
					CarOutline
				)}
			{/if}
			{@render menuItem($t('adventures.note'), create('note'), close, NoteTextOutline)}
			{@render menuItem(
				$t('adventures.checklist'),
				create('checklist'),
				close,
				CheckboxMarkedOutline
			)}
			{#if target.dayIndex}
				{@const file = (kind: 'trail' | 'activity' | 'photos') => () =>
					openFile(kind, target.dayIndex)}
				<li class="menu-title pt-2">
					{$t('itinerary.day_n', { values: { n: target.dayIndex } })}
				</li>
				{@render menuItem($t('itinerary.day_trail'), file('trail'), close, Hiking)}
				{@render menuItem($t('itinerary.day_activity'), file('activity'), close, RunFast)}
				{@render menuItem($t('itinerary.day_photos'), file('photos'), close, ImageMultipleOutline)}
			{/if}
		{/snippet}
	</Menu>
{/snippet}

{#snippet planRow(
	row: PlanRow,
	options: {
		draggable: boolean;
		projected: boolean;
		continuation?: boolean;
		dayIndex?: number | null;
	}
)}
	{#if locationsPending && row.type === 'location' && !row.object}
		<div
			class={[
				'flex items-center gap-2 rounded-xl border border-base-300 bg-base-100 px-2.5',
				options.continuation ? 'border-dashed py-1.5' : 'py-2 shadow-sm'
			]}
			data-plan-row-loading
		>
			<div
				class={['skeleton shrink-0 rounded-lg', options.continuation ? 'h-7 w-7' : 'h-9 w-9']}
			></div>
			<div class="min-w-0 flex-1 space-y-1.5">
				<div class="skeleton h-4 w-2/5"></div>
				<div class="skeleton h-3 w-3/5"></div>
			</div>
		</div>
	{:else}
		<DayPlanRow
			{row}
			{canModify}
			{dateFormat}
			hasProjectedDate={options.projected}
			draggable={options.draggable}
			continuation={options.continuation}
			dayIndex={options.dayIndex}
			stopNumber={stopNumber(row, options.dayIndex)}
			{readMode}
			{collection}
			onLogVisit={logVisit}
			onUpdateVisit={updateVisit}
			onVisitPhotos={() => void refetch(false)}
			onJoinVisit={joinVisit}
			onLeaveVisit={leaveVisit}
			{currentUserUuid}
			onEditObject={editObject}
			onViewObject={viewObject}
			onEditPlacement={(target) =>
				(placementEdit = {
					mode: target.item ? 'edit' : 'add',
					row: target,
					dayIndex: target.item?.day_index ?? null
				})}
			onMoveToDay={moveToDay}
			onMoveToIdeas={moveToIdeas}
			onAddAgain={(target) => (placementEdit = { mode: 'add', row: target, dayIndex: null })}
			onRemove={removeChoices(collection, row, currentUserUuid).length ? askRemove : undefined}
		/>
	{/if}
{/snippet}

{#snippet zone(
	key: string,
	label: string,
	rows: PlanRow[],
	projected: boolean,
	emptyText: string,
	open = true
)}
	<div class={['relative', !open && 'h-full']}>
		<!-- Closed, the rows stay in the DOM: the zone needs its full list while dragging, and still
		     takes a drop anywhere on its line. -->
		<div
			class={[
				'flex flex-col gap-2 rounded-box',
				!open ? 'h-full overflow-hidden' : rows.length === 0 && 'min-h-9'
			]}
			aria-label={label}
			use:dragHandleZone={zoneOptions(key, rows)}
			onconsider={(e) => handleConsider(key, e)}
			onfinalize={(e) => handleFinalize(key, e)}
		>
			{#each rows as row (row.id)}
				<div
					animate:flip={{ duration: prefersReducedMotion.current ? 0 : FLIP_MS }}
					class={[isShadow(row) ? (open ? 'opacity-40' : 'h-full opacity-0') : !open && 'hidden']}
				>
					{@render planRow(row, { draggable: planning, projected })}
				</div>
			{/each}
		</div>
		{#if open && rows.length === 0}
			<p
				class="pointer-events-none absolute inset-0 flex items-center justify-center rounded-xl border border-dashed border-base-300 px-3 text-center text-sm text-base-content/70"
			>
				{emptyText}
			</p>
		{/if}
	</div>
{/snippet}

<div class="flex gap-2">
	<div class="plan-sections min-w-0 flex-1 space-y-3" {@attach trackSections}>
		<!-- About the trip, and how the plan is shown. The page header has the dates. -->
		{#if canSwitch || showTimezone || collection.description || collection.link}
			<div class="@container space-y-1.5 rounded-xl bg-base-200 px-3 py-2">
				<CollectionAbout {collection} />
				{#if canSwitch || showTimezone}
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
						{#if canSwitch}
							<div class="w-44">
								<SegmentedControl
									label={$t('collection.plan_mode')}
									options={[
										{ value: 'edit', label: $t('collection.editing') },
										{ value: 'read', label: $t('collection.viewing') }
									]}
									value={readMode ? 'read' : 'edit'}
									onChange={(mode) => onReadMode?.(mode === 'read')}
								/>
							</div>
						{/if}
						{#if showTimezone}
							<span class="text-xs text-base-content/70 max-sm:order-last max-sm:w-full">
								{$t('itinerary.times_in', { values: { zone: collection.timezone } })}
							</span>
						{/if}
						<div class="ms-auto flex shrink-0 items-center">
							{#if saving}
								<span class="loading loading-spinner loading-xs opacity-70"></span>
							{/if}
							{#if planning && anchored}
								<button
									type="button"
									class="btn btn-ghost btn-sm gap-1.5 px-2"
									aria-label={$t('itinerary.shift_dates')}
									aria-expanded={shiftingDates}
									title={$t('itinerary.shift_dates')}
									onclick={() => (shiftingDates ? (shiftingDates = false) : openShift())}
								>
									{#if shiftingDates}
										<Close class="h-4 w-4" />
									{:else}
										<CalendarArrowRight class="h-4 w-4" />
									{/if}
									<span class="hidden font-medium @xl:inline">{$t('itinerary.shift_dates')}</span>
								</button>
							{/if}
							{#if planning}
								<button
									type="button"
									class="btn btn-ghost btn-sm gap-1.5 px-2"
									aria-label={$t('itinerary.edit_days')}
									aria-expanded={editingDuration}
									title={$t('itinerary.edit_days')}
									onclick={() => (editingDuration ? (editingDuration = false) : openDuration())}
								>
									{#if editingDuration}
										<Close class="h-4 w-4" />
									{:else}
										<CalendarEdit class="h-4 w-4" />
									{/if}
									<span class="hidden font-medium @xl:inline">{$t('itinerary.edit_days')}</span>
								</button>
							{/if}
						</div>
					</div>
				{/if}

				{#if editingDuration}
					<form
						class="mt-1.5 flex flex-wrap items-end gap-2 border-t border-base-300 pt-2"
						onsubmit={applyDuration}
					>
						<label class="flex flex-col gap-1">
							<span class="text-xs text-base-content/70">{$t('itinerary.days_label')}</span>
							<input
								type="number"
								class="input input-xs w-20 bg-base-100"
								min="1"
								bind:value={durationCount}
								required
							/>
						</label>
						<label class="flex flex-col gap-1">
							<span class="text-xs text-base-content/70">{$t('itinerary.start_date_optional')}</span
							>
							<DateInput size="xs" class="w-40!" bind:value={durationStart} />
						</label>
						<button type="submit" class="btn btn-xs btn-primary" disabled={saving}>
							{$t('itinerary.apply')}
						</button>
					</form>
				{/if}

				{#if shiftingDates}
					<form
						class="mt-1.5 flex flex-wrap items-end gap-2 border-t border-base-300 pt-2"
						onsubmit={applyShift}
					>
						<label class="flex flex-col gap-1">
							<span class="text-xs text-base-content/70">{$t('itinerary.shift_by_days')}</span>
							<input
								type="number"
								class="input input-xs w-20 bg-base-100"
								step="1"
								value={shiftDays}
								oninput={(e) => setShiftDays(e.currentTarget.valueAsNumber)}
							/>
						</label>
						<label class="flex flex-col gap-1">
							<span class="text-xs text-base-content/70">{$t('itinerary.new_start_date')}</span>
							<DateInput
								size="xs"
								class="w-40!"
								value={shiftStart}
								clearable={false}
								onchange={(value) => value && setShiftStart(value)}
							/>
						</label>
						<button type="submit" class="btn btn-xs btn-primary" disabled={saving || !shiftDays}>
							{$t('itinerary.shift')}
						</button>
						<p class="w-full text-xs text-base-content/70">{$t('itinerary.shift_dates_hint')}</p>
					</form>
				{/if}
			</div>
		{/if}

		{#if planning && isEmpty}
			<section class="rounded-box border border-primary/40 bg-primary/5 p-4 sm:p-5">
				<div class="flex items-start gap-3">
					<MapSearch class="icon-tile text-primary" />
					<div class="min-w-0">
						<h3 class="text-lg leading-tight font-bold">{$t('itinerary.first_stop_title')}</h3>
						<p class="text-sm text-base-content/70">{$t('itinerary.first_stop_desc')}</p>
					</div>
				</div>
				<PlaceSearchAdd
					{collection}
					{user}
					dayPicker
					initialDay={1}
					class="relative z-20 mt-3"
					onAdded={(location, item) => {
						upsertObject('location', location);
						if (item) upsertItems([item]);
						else ideasOpen = true;
					}}
				/>
				<div class="mt-3 flex flex-wrap items-center gap-2 text-sm">
					<span class="text-base-content/70">{$t('itinerary.first_stop_or')}</span>
					{#each FIRST_STEPS as step (step.type)}
						<button
							type="button"
							class="btn btn-outline btn-sm"
							onclick={() => startCreate(step.type, { dayIndex: 1, isGlobal: false })}
						>
							<step.icon class="h-4 w-4" />
							{$t(step.label)}
						</button>
					{/each}
				</div>
			</section>
		{/if}

		<h2 class="sr-only">{$t('collection.plan')}</h2>

		<!-- What belongs to no day: one line each, so the days come first. -->
		{#if planning || zones.global.length > 0 || ideasTotal > 0}
			<div class="@container">
				<div class="grid gap-2 @lg:grid-cols-2">
					{#if planning || zones.global.length > 0}
						<PlanDrawer
							id="global"
							title={$t('itinerary.trip_wide')}
							hint={$t('itinerary.trip_wide_desc')}
							icon={NotesIcon}
							iconClass="text-primary"
							count={zones.global.length}
							bind:open={notesOpen}
						>
							{#snippet actions()}
								{#if planning}{@render addMenu({ dayIndex: null, isGlobal: true })}{/if}
							{/snippet}
							{@render zone(
								'global',
								$t('itinerary.trip_wide'),
								zones.global,
								false,
								$t(planning ? 'itinerary.trip_wide_empty' : 'itinerary.trip_wide_empty_read'),
								notesOpen
							)}
						</PlanDrawer>
					{/if}
					{#if planning || ideasTotal > 0}
						<PlanDrawer
							id="ideas"
							title={$t('itinerary.ideas')}
							hint={$t(planning ? 'itinerary.ideas_desc' : 'itinerary.ideas_desc_read')}
							icon={Lightbulb}
							iconClass="text-warning"
							count={ideasTotal}
							highlighted={highlightKey === 'ideas'}
							bind:open={ideasOpen}
						>
							{#snippet actions()}
								{#if planning}{@render addMenu({ dayIndex: null, isGlobal: false })}{/if}
							{/snippet}
							{@render zone(
								'ideas',
								$t('itinerary.ideas'),
								zones.ideas,
								false,
								$t('itinerary.ideas_empty'),
								ideasOpen
							)}
							<div class={[!ideasOpen && 'hidden']}>
								<DayFileRows
									bind:collection
									day={null}
									{canModify}
									{readMode}
									{anchored}
									bind:rowCount={ideasFileRows}
								/>
							</div>
						</PlanDrawer>
					{/if}
				</div>
			</div>
		{/if}

		<!-- Days -->
		{#each days as day (day.id)}
			{@const key = dayZone(day.id)}
			{@const rows = zones[key] ?? []}
			{@const carried = continuing.get(day.index ?? 0) ?? []}
			{@const loggable = loggableCount(day)}
			<section
				id={`plan-section-${day.index}`}
				data-plan-section={String(day.index)}
				class="card border border-base-300 bg-base-200 transition-shadow"
				class:ring-2={highlightKey === key || selectedDay === day.index}
				class:ring-primary={highlightKey === key || selectedDay === day.index}
			>
				<div class="card-body gap-2.5 p-3 sm:p-4">
					<div class="flex flex-wrap items-start gap-x-3 gap-y-1">
						<!-- The day's color and number, as on its pins. -->
						<button
							type="button"
							class="grid h-10 w-10 shrink-0 cursor-pointer place-items-center rounded-lg text-lg font-bold text-white transition hover:brightness-110"
							style:background={dayPinColor(day.index ?? 1)}
							aria-label={$t('itinerary.show_day_on_map', { values: { n: day.index } })}
							title={$t('itinerary.show_day_on_map', { values: { n: day.index } })}
							aria-pressed={selectedDay === day.index}
							onclick={() => onSelectDay?.(day.index ?? 0)}
						>
							{day.index}
						</button>
						<div class="min-w-0 flex-1">
							{#if planning && dayFieldEditing(day, 'name')}
								<input
									type="text"
									class="input input-sm w-full bg-base-100"
									placeholder={$t('itinerary.name_day')}
									aria-label={$t('itinerary.name_day')}
									value={day.name ?? ''}
									{@attach focusField}
									onblur={(e) => commitDayField(day, 'name', e.currentTarget.value)}
									onkeydown={(e) => {
										if (e.key === 'Enter' && !e.isComposing) e.currentTarget.blur();
									}}
								/>
							{:else}
								<h3 class="leading-tight font-bold wrap-anywhere">
									{#if planning && day.name}
										<button
											type="button"
											class="cursor-pointer text-start hover:text-primary"
											title={$t('itinerary.rename_day')}
											onclick={() => openDayField(day.id, 'name')}
										>
											{day.name}
										</button>
									{:else}
										{day.name || dayTitle(day)}
									{/if}
								</h3>
							{/if}
							{#if day.name || day.date}
								<p class="flex flex-wrap items-center gap-x-1.5 text-sm text-base-content/70">
									{[day.name && dayTitle(day), day.date && shortDayDate(day.date)]
										.filter(Boolean)
										.join(' · ')}
									{#if day.date === tripDate}
										<span class="badge badge-primary badge-sm">{$t('calendar.today')}</span>
									{/if}
								</p>
							{/if}
						</div>

						{#if canModify}
							<div class="ms-auto flex shrink-0 items-center gap-1">
								{#if planning && outOfTimeOrder(rows)}
									<button
										type="button"
										class="btn btn-sm btn-ghost gap-1 max-sm:px-2"
										aria-label={$t('itinerary.sort_by_time')}
										title={$t('itinerary.sort_by_time')}
										disabled={saving}
										onclick={() => sortDay(day)}
									>
										<SortClock class="h-5 w-5 sm:h-4 sm:w-4" />
										<span class="max-sm:hidden">{$t('itinerary.sort_by_time')}</span>
									</button>
								{/if}
								{#if loggable > 0 && !locationsPending && logDayPromptFor !== day.id}
									<button
										type="button"
										class="btn btn-sm btn-ghost gap-1 max-sm:px-2"
										aria-label={$t('itinerary.log_day')}
										title={$t('itinerary.log_day')}
										disabled={loggingDay === day.id}
										onclick={() => logDay(day)}
									>
										{#if loggingDay === day.id}
											<span class="loading loading-spinner loading-xs"></span>
										{:else}
											<CheckAll class="h-5 w-5 sm:h-4 sm:w-4" />
										{/if}
										<span class="max-sm:hidden">{$t('itinerary.log_day')}</span>
									</button>
									{#if oneTapDay}
										<span class="text-xs text-base-content/70">
											<!-- On a phone only "Change" shows; its title still names the group. -->
											<span class="max-sm:hidden">
												{$t('itinerary.log_with', { values: { names: rememberedDayNames } })}
												<span aria-hidden="true">·</span>
											</span>
											<button
												type="button"
												class="link link-hover text-xs"
												title={$t('itinerary.log_with', { values: { names: rememberedDayNames } })}
												aria-label={$t('itinerary.change_who_went')}
												disabled={loggingDay === day.id}
												onclick={() => askLogDay(day)}
											>
												{$t('itinerary.change')}
											</button>
										</span>
									{/if}
								{/if}
								{#if planning}
									{@render addMenu({ dayIndex: day.index ?? null, isGlobal: false })}
									{@const index = day.index ?? 1}
									<Menu label={$t('itinerary.day_actions')}>
										{#snippet trigger()}<DotsHorizontal class="h-5 w-5" />{/snippet}
										{#snippet children({ close })}
											{@render menuItem(
												$t(day.name ? 'itinerary.rename_day' : 'itinerary.name_day'),
												() => openDayField(day.id, 'name'),
												close
											)}
											{@render menuItem(
												$t(
													day.description
														? 'itinerary.edit_description'
														: 'itinerary.add_description'
												),
												() => openDayField(day.id, 'description'),
												close
											)}
											<li class="my-1 h-px bg-base-300" role="separator"></li>
											{@render menuItem(
												$t('itinerary.insert_day_before'),
												() => insertDay(index),
												close
											)}
											{@render menuItem(
												$t('itinerary.insert_day_after'),
												() => insertDay(index + 1),
												close
											)}
											{@render menuItem(
												$t('itinerary.duplicate_day'),
												() => addDay('days/duplicate', { day: day.id }),
												close
											)}
											{#if index > 1}
												{@render menuItem(
													$t('itinerary.move_day_earlier'),
													() => moveDay(day, index - 1),
													close
												)}
											{/if}
											{#if index < dayCount}
												{@render menuItem(
													$t('itinerary.move_day_later'),
													() => moveDay(day, index + 1),
													close
												)}
											{/if}
											{@render menuItem(
												$t('itinerary.copy_day_link'),
												() => copyDayLink(day),
												close
											)}
											{#if dayCount > 1}
												<li class="my-1 h-px bg-base-300" role="separator"></li>
												<li>
													<button
														type="button"
														class="text-error"
														onclick={() => {
															close();
															requestDeleteDay(day);
														}}
													>
														{$t('itinerary.delete_day')}…
													</button>
												</li>
											{/if}
										{/snippet}
									</Menu>
								{/if}
							</div>
						{/if}
					</div>

					{#if planning && dayFieldEditing(day, 'description')}
						<textarea
							class="textarea w-full bg-base-100"
							rows="3"
							placeholder={$t('itinerary.add_description')}
							aria-label={$t('itinerary.add_description')}
							value={day.description ?? ''}
							{@attach focusField}
							onblur={(e) => commitDayField(day, 'description', e.currentTarget.value)}
						></textarea>
					{:else if day.description}
						<p class="text-sm whitespace-pre-line text-base-content/70 wrap-anywhere">
							{day.description}
						</p>
					{/if}

					{#if logDayPromptFor === day.id}
						<form
							class="flex flex-wrap items-center gap-2"
							onsubmit={(e) => {
								e.preventDefault();
								void logDay(
									day,
									anchored && !logDayDateRequired ? undefined : logDayDate,
									hasCompany ? logDayTravelers : undefined
								);
							}}
						>
							{#if hasCompany}
								<div class="w-full">
									<p class="mb-1 text-sm font-medium">{$t('visits.who_was_there')}</p>
									<TravelerPicker
										candidates={collaborators}
										bind:selected={logDayTravelers}
										{currentUserUuid}
										hideLegend
									/>
								</div>
							{/if}
							{#if !anchored || logDayDateRequired}
								<span class="text-sm">{$t('itinerary.visit_date')}</span>
							{/if}
							<div class="flex flex-wrap items-center gap-2">
								{#if !anchored || logDayDateRequired}
									<DateInput
										size="sm"
										class="w-40!"
										bind:value={logDayDate}
										max={logDayMaxDate}
										clearable={false}
										aria-label={$t('itinerary.visit_date')}
									/>
								{/if}
								<button
									type="submit"
									class="btn btn-sm btn-primary"
									disabled={loggingDay === day.id ||
										!logDayDate ||
										(hasCompany && logDayTravelers.length === 0)}
								>
									{$t('itinerary.log_day')}
								</button>
								<button
									type="button"
									class="btn btn-sm btn-ghost btn-square"
									aria-label={$t('about.close')}
									onclick={() => {
										logDayPromptFor = null;
										logDayDateRequired = false;
									}}
								>
									<Close class="h-4 w-4" />
								</button>
							</div>
						</form>
					{/if}

					{#if carried.length > 0}
						<div class="flex flex-col gap-2">
							{#each carried as row (row.id)}
								{@render planRow(row, {
									draggable: false,
									projected: anchored,
									continuation: true,
									dayIndex: day.index
								})}
							{/each}
						</div>
					{/if}

					{@render zone(
						key,
						day.name || dayTitle(day),
						rows,
						anchored,
						carried.length > 0 ? $t('itinerary.drop_plans_here') : $t('itinerary.no_plans_for_day')
					)}
					<DayFileRows
						bind:collection
						{day}
						{canModify}
						{readMode}
						{anchored}
						{currentUserUuid}
						onLogged={(result) => {
							if (result.item) upsertItems([result.item]);
							if (result.visit)
								addVisits([result.visit], { [String(result.visit.location)]: result.tripVisit });
						}}
						onEditActivity={(activity) => (fileDialog = { kind: 'activity', day, activity })}
					/>
				</div>
			</section>
		{/each}

		{#if planning}
			<div class="flex justify-center">
				<button type="button" class="btn btn-outline gap-2" onclick={() => insertDay()}>
					<Plus class="h-5 w-5" />
					{$t('itinerary.add_day')}
				</button>
			</div>
		{/if}
	</div>

	{#if days.length > 0}
		<div class="w-10 shrink-0 lg:w-8">
			<nav
				class="day-rail sticky top-2 z-30 short:top-[calc(var(--navbar-height)+0.5rem)] flex w-10 flex-col items-center overflow-x-hidden lg:w-8 overflow-y-auto rounded-full border border-base-300 bg-base-100/90 px-1 py-1.5 shadow-lg backdrop-blur-lg"
				aria-label={$t('itinerary.jump_to_day')}
				{@attach fitRail}
			>
				{#if planning || zones.global.length > 0}
					<button
						type="button"
						data-jump="global"
						class={RAIL_HIT}
						aria-current={activeSection === 'global' ? 'true' : undefined}
						title={jumpLabel('global')}
						onmousedown={(e) => e.preventDefault()}
						onclick={() => jumpTo('global')}
					>
						<span
							class={[
								RAIL_DOT,
								'text-primary',
								activeSection === 'global'
									? 'bg-primary/15 ring-2 ring-primary'
									: 'group-hover:bg-base-200'
							]}
						>
							<NotesIcon class="h-3.5 w-3.5" />
						</span>
					</button>
				{/if}
				{#if planning || ideasTotal > 0}
					<button
						type="button"
						data-jump="ideas"
						class={RAIL_HIT}
						aria-current={activeSection === 'ideas' ? 'true' : undefined}
						title={jumpLabel('ideas')}
						onmousedown={(e) => e.preventDefault()}
						onclick={() => jumpTo('ideas')}
					>
						<span
							class={[
								RAIL_DOT,
								'text-warning',
								activeSection === 'ideas'
									? 'bg-warning/15 ring-2 ring-warning'
									: 'group-hover:bg-base-200'
							]}
						>
							<Lightbulb class="h-3.5 w-3.5" />
						</span>
					</button>
				{/if}
				{#each days as day (day.id)}
					{@const id = String(day.index)}
					<button
						type="button"
						data-jump={id}
						class={RAIL_HIT}
						aria-current={activeSection === id ? 'true' : undefined}
						title={jumpLabel(id)}
						onmousedown={(e) => e.preventDefault()}
						onclick={() => jumpTo(id)}
					>
						<span
							class={[
								RAIL_DOT,
								'text-[10px] font-bold text-white',
								activeSection === id && 'ring-2 ring-inset ring-base-content',
								activeSection !== id &&
									selectedDay === day.index &&
									'ring-2 ring-inset ring-primary'
							]}
							style:background={day.index ? dayPinColor(day.index) : undefined}
						>
							{day.index}
						</span>
					</button>
				{/each}
			</nav>
		</div>
	{/if}
</div>

{#if fileDialog}
	<DayFileDialog
		bind:collection
		day={fileDialog.day}
		kind={fileDialog.kind}
		activity={fileDialog.activity}
		onClose={() => (fileDialog = null)}
	/>
{/if}

{#if destinationPrompt}
	<AppDialog
		size="sm"
		icon={destinationPrompt.kind === 'delete' ? DeleteDayIcon : MoveStopsIcon}
		tone={destinationPrompt.kind === 'delete' ? 'error' : 'primary'}
		title={destinationPrompt.kind === 'delete'
			? $t('itinerary.delete_day_title', { values: { n: destinationPrompt.day.index } })
			: $t('itinerary.destination_title')}
		busy={saving}
		onClose={() => (destinationPrompt = null)}
	>
		<form id="destination-form" class="space-y-4" onsubmit={resolveDestination}>
			{#if destinationPrompt.kind === 'duration'}
				<p class="text-base-content/70">
					{$t('itinerary.destination_desc_days', {
						values: {
							count: destinationPrompt.removed,
							stopCount: destinationPrompt.dayIndexes.length,
							days: destinationPrompt.dayIndexes.join(', ')
						}
					})}
				</p>
			{:else if destinationPrompt.day.name?.trim() || destinationPrompt.day.description?.trim()}
				<p class="text-base-content/70">
					{#if destinationPrompt.day.name}<strong>{destinationPrompt.day.name}</strong>.{/if}
					{$t('itinerary.delete_day_text_lost')}
				</p>
			{/if}
			{#if destinationPrompt.kind === 'delete' && copiesOn(destinationPrompt.day).length > 0}
				<p class="text-base-content/70">{$t('itinerary.delete_day_copies')}</p>
			{/if}
			{#if destinationPrompt.kind === 'duration' || destinationPrompt.count > 0}
				<label class="block">
					{#if destinationPrompt.kind === 'delete'}
						<span class="field-label">
							{$t('itinerary.delete_day_move', { values: { count: destinationPrompt.count } })}
						</span>
					{/if}
					<select
						class="select w-full"
						aria-label={destinationPrompt.kind === 'duration'
							? $t('itinerary.destination_title')
							: undefined}
						bind:value={destinationChoice}
					>
						<option value="ideas">{$t('itinerary.ideas')}</option>
						{#each destinationDays as day (day.id)}
							<option value={day.id}>
								{[dayTitle(day), day.date && shortDayDate(day.date), day.name]
									.filter(Boolean)
									.join(' · ')}
							</option>
						{/each}
					</select>
				</label>
			{/if}
		</form>
		{#snippet footer({ close })}
			<button type="button" class="btn btn-outline" disabled={saving} onclick={close}
				>{$t('adventures.cancel')}</button
			>
			<button
				type="submit"
				form="destination-form"
				class={['btn', destinationPrompt?.kind === 'delete' ? 'btn-error' : 'btn-primary']}
				disabled={saving}
			>
				{destinationPrompt?.kind === 'delete' ? $t('itinerary.delete_day') : $t('itinerary.apply')}
			</button>
		{/snippet}
	</AppDialog>
{/if}

{#if removing}
	{@const row = removing}
	<RemoveFromPlanDialog
		name={row.object?.name ?? $t('itinerary.item_not_found')}
		choices={removeChoices(collection, row, currentUserUuid)}
		dayIndex={row.item?.day_index ?? null}
		onOtherDays={otherStops(row).length > 0}
		isLocation={row.type === 'location'}
		visited={Boolean(row.item?.logged_visit)}
		visit={recordedVisit(collection, row.item)}
		canDeleteVisit={Boolean(
			currentUserUuid && (row.object as Location | null)?.user?.uuid === currentUserUuid
		)}
		busy={saving}
		onconfirm={(choice, deleteVisit) => void remove(row, choice, deleteVisit)}
		onclose={() => (removing = null)}
	/>
{/if}

{#if unlinking}
	{@const row = unlinking}
	{#key row.objectId}
		<UnlinkPlaceDialog
			locationId={row.objectId}
			collectionId={collection.id}
			collectionName={collection.name}
			meUuid={currentUserUuid}
			addedByCollaborator={addedByCollaborator(row.object as Location | null)}
			ownerUuid={(row.object as Location | null)?.user?.uuid ?? null}
			canDelete={Boolean((row.object as Location | null)?.can_delete)}
			ondelete={() => {
				// ``row`` follows ``unlinking``: read it before closing.
				deletingLocation = row;
				unlinking = null;
			}}
			quietPlacements={Infinity}
			ideasOnly={!row.item?.day_index && otherStops(row).length === 0}
			onunlinked={(_removed, undo) => unlinked(row, undo)}
			onrelinked={() => relinked(row)}
			onclose={() => (unlinking = null)}
		/>
	{/key}
{/if}

{#if deletingLocation?.object}
	{@const row = deletingLocation}
	{#key row.id}
		<LocationDeleteConfirm
			location={row.object as Location}
			meUuid={currentUserUuid}
			ondeleted={() => dropLocation(row)}
			onclose={() => (deletingLocation = null)}
		/>
	{/key}
{/if}

{#if placementEdit}
	<DayPlacementModal
		mode={placementEdit.mode}
		row={placementEdit.row}
		{days}
		{dateFormat}
		initialDayIndex={placementEdit.dayIndex}
		onSave={savePlacement}
		onClose={() => (placementEdit = null)}
		onEditRecord={() => {
			const row = placementEdit?.row;
			placementEdit = null;
			if (row) editObject(row);
		}}
	/>
{/if}

{#if openModal === 'location'}
	<LocationModal
		on:close={closeLocationModal}
		on:quickAddCreated={(e) => handleQuickAdd('location', e)}
		{user}
		locationToEdit={locationToEdit ?? undefined}
		bind:location={locationDraft}
		{collection}
		initialPhotoDate={locationToEdit ? null : createDate}
	/>
{/if}

{#if openModal === 'lodging'}
	<LodgingModal
		on:close={closeLodgingModal}
		on:quickAddCreated={(e) => handleQuickAdd('lodging', e)}
		{user}
		{lodgingToEdit}
		bind:lodging={lodgingDraft}
		{collection}
		initialVisitDate={lodgingToEdit ? null : createDate}
	/>
{/if}

{#if openModal === 'transportation'}
	<TransportationModal
		on:close={closeTransportationModal}
		{user}
		transportationToEdit={transportationToEdit ?? undefined}
		bind:transportation={transportationDraft}
		{collection}
		initialVisitDate={transportationToEdit ? null : createDate}
	/>
{/if}

{#if viewing?.type === 'note' && viewing.row.object}
	<NoteViewDialog
		note={viewing.row.object as Note}
		{user}
		onEdit={canModify && !readMode
			? () => {
					const row = viewing!.row;
					viewing = null;
					editObject(row);
				}
			: null}
		onClose={() => (viewing = null)}
	/>
{/if}

{#if viewing?.type === 'checklist' && viewing.row.object}
	<ChecklistViewDialog
		checklist={viewing.row.object as Checklist}
		{user}
		canToggle={canModify}
		onEdit={canModify && !readMode
			? () => {
					const row = viewing!.row;
					viewing = null;
					editObject(row);
				}
			: null}
		onUpdate={(data) => upsertObject('checklist', data)}
		onClose={() => (viewing = null)}
	/>
{/if}

{#if openModal === 'note'}
	<NoteModal
		on:close={finishModal}
		{collection}
		{user}
		note={noteToEdit}
		on:create={(e) => void handleNoteSaved('note', e.detail, true)}
		on:save={(e) => void handleNoteSaved('note', e.detail, false)}
		initialVisitDate={noteToEdit ? null : createDate}
	/>
{/if}

{#if openModal === 'checklist'}
	<ChecklistModal
		on:close={finishModal}
		{collection}
		{user}
		checklist={checklistToEdit}
		on:create={(e) => void handleNoteSaved('checklist', e.detail, true)}
		on:save={(e) => void handleNoteSaved('checklist', e.detail, false)}
		initialVisitDate={checklistToEdit ? null : createDate}
	/>
{/if}

<style>
	.plan-sections {
		padding-bottom: 70vh;
		overflow-anchor: none;
	}
	.day-rail {
		scrollbar-width: none;
	}
	.day-rail::-webkit-scrollbar {
		display: none;
	}
</style>
