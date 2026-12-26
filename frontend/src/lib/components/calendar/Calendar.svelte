<script lang="ts">
	import { Calendar, DayGrid, TimeGrid } from '@event-calendar/core';
	import '@event-calendar/core/index.css';
	import { t } from 'svelte-i18n';
	import { createEventDispatcher, onMount } from 'svelte';
	import type { CalendarDisplayEvent } from '#lib/calendar/types.js';
	import { toWallClockEvents } from '#lib/calendar/events.js';

	interface Props {
		events?: CalendarDisplayEvent[];
		height?: string;
		view?: string;
		initialDate?: string | Date | null;
		bare?: boolean;
	}

	let {
		events = [],
		height = 'auto',
		view = 'dayGridMonth',
		initialDate = null,
		bare = false
	}: Props = $props();

	const dispatch = createEventDispatcher<{
		eventClick: CalendarDisplayEvent;
		/** `start` to `end` is what is drawn; `from` to `to` the month or week itself, with its name. */
		datesSet: { start: Date; end: Date; from: Date; to: Date; title: string };
	}>();

	let plugins = [TimeGrid, DayGrid];
	let styleInjected = false;
	let calendar = $state<ReturnType<typeof Calendar> | null>(null);

	/** Move to the month or week of a day. */
	export function goTo(day: string) {
		(calendar as any)?.setOption('date', day);
	}

	let options = $derived({
		view,
		// On the clock each event was built in, not converted to the device zone.
		events: toWallClockEvents(events),
		date: initialDate || undefined,
		headerToolbar: {
			start: 'prev,next today',
			center: 'title',
			end: ''
		},
		buttonText: {
			today: $t('calendar.today'),
			prev: $t('adventures.previous'),
			next: $t('adventures.next')
		},
		height,
		eventDisplay: 'block',
		// A weekday and its number fit seven columns on a phone; the title names the month.
		views: { timeGridWeek: { dayHeaderFormat: { weekday: 'short', day: 'numeric' } as const } },
		// Rows grow to fit their events; empty weeks stay short.
		dayMaxEvents: false,
		moreLinkText: (num: number) => $t('calendar.more_events', { values: { count: num } }),
		eventClick: (info: Calendar.EventClickInfo) => {
			dispatch('eventClick', info.event as unknown as CalendarDisplayEvent);
		},
		datesSet: (info: Calendar.DatesSetInfo) => {
			dispatch('datesSet', {
				start: info.start,
				end: info.end,
				from: info.view.currentStart,
				to: info.view.currentEnd,
				title: info.view.title
			});
		},
		// A journey that lands on another clock: the time-grid block names the real arrival (with its
		// zone) instead of the grid's "start - end" on the departure clock. Other events keep the default.
		eventContent: (info: Calendar.EventContentInfo) => {
			const label = (info.event.extendedProps as { gridTimeText?: string } | undefined)
				?.gridTimeText;
			if (!label || info.event.allDay || !info.view.type.startsWith('timeGrid')) return undefined;
			const time = document.createElement('time');
			time.className = 'ec-event-time';
			time.textContent = label;
			const title = document.createElement('h4');
			title.className = 'ec-event-title';
			title.textContent = info.event.title as string;
			return { domNodes: [time, title] };
		},
		eventMouseEnter: (info: Calendar.MouseEnterInfo) => {
			info.el.style.cursor = 'pointer';
		}
	});

	onMount(() => {
		if (styleInjected || document.getElementById('adventurelog-calendar-styles')) return;
		const style = document.createElement('style');
		style.id = 'adventurelog-calendar-styles';
		style.textContent = `
			/* Map the calendar's theme variables onto the app (daisyUI) theme so every part of it,
			   including the weekday header, time sidebars and the "+N more" popup, follows light/dark. */
			.ec.ec {
				color-scheme: inherit;
				--ec-bg-color: var(--color-base-100);
				--ec-text-color: var(--color-base-content);
				--ec-border-color: var(--color-base-300);
				--ec-color-400: color-mix(in oklab, var(--color-base-content) 40%, var(--color-base-100));
				--ec-color-300: var(--color-base-300);
				--ec-color-200: var(--color-base-200);
				--ec-color-100: var(--color-base-100);
				--ec-color-50: var(--color-base-100);
				--ec-today-bg-color: var(--color-base-200);
				--ec-highlight-color: color-mix(in oklab, var(--color-primary) 15%, var(--color-base-100));
				--ec-popup-bg-color: var(--color-base-100);
			}
			.ec-toolbar {
				background: var(--color-base-200) !important;
				border-radius: 0.75rem !important;
				padding: 1rem !important;
				margin-bottom: 1rem !important;
				border: 1px solid var(--color-base-300) !important;
			}
			.ec-button {
				background: var(--color-base-300) !important;
				border: 1px solid var(--color-base-300) !important;
				color: var(--color-base-content) !important;
				border-radius: 0.5rem !important;
				padding: 0.45rem 0.85rem !important;
				font-weight: 500 !important;
			}
			.ec-button:hover {
				background: var(--color-base-100) !important;
			}
			.ec-button.ec-button-active {
				background: var(--color-primary) !important;
				color: var(--color-primary-content) !important;
			}
			.ec-day {
				background: var(--color-base-100) !important;
				border: 1px solid var(--color-base-300) !important;
			}
			.ec-day.ec-today {
				background: color-mix(in oklab, var(--color-primary) 14%, var(--color-base-100)) !important;
			}
			.ec-event {
				/* The type's color a shade darker, so the white text on it can be read. */
				background-image: linear-gradient(rgb(0 0 0 / 0.3) 0 0);
				border-radius: 0.375rem !important;
				padding: 0.2rem 0.45rem !important;
				font-size: 0.72rem !important;
				font-weight: 600 !important;
				border-width: 0 !important;
			}
			.ec-toolbar .ec-title {
				font-size: 1.125rem !important;
				font-weight: 700 !important;
			}
			@media (max-width: 639px) {
				/* Room for a word in a column a seventh of the screen wide. */
				.ec-event {
					padding: 0.15rem 0.2rem !important;
					font-size: 0.65rem !important;
				}
				.ec-event .ec-event-title {
					text-overflow: clip !important;
				}
				.ec-col-head,
				.ec-time-grid .ec-sidebar {
					font-size: 0.75rem;
				}
				/* The month on its own row, the buttons on one row under it. */
				.ec-toolbar {
					padding: 0.5rem !important;
					gap: 0.5rem;
					flex-wrap: wrap;
					justify-content: space-between;
				}
				.ec-toolbar > :nth-child(2) {
					order: -1;
					flex-basis: 100%;
					justify-content: center;
				}
				.ec-toolbar > * {
					flex-wrap: nowrap !important;
				}
				.ec-toolbar .ec-title {
					font-size: 1rem !important;
					white-space: nowrap;
					overflow: hidden;
					text-overflow: ellipsis;
				}
				.ec-button {
					padding: 0.35rem 0.55rem !important;
					font-size: 0.875rem;
				}
			}
			.ec-view {
				background: var(--color-base-100) !important;
				border-radius: 0.75rem !important;
				overflow: hidden !important;
			}
		`;
		document.head.appendChild(style);
		styleInjected = true;
	});
</script>

{#if bare}
	<Calendar bind:this={calendar} {plugins} {options} />
{:else}
	<div class="rounded-2xl border border-base-300/60 bg-base-100 overflow-hidden">
		<Calendar bind:this={calendar} {plugins} {options} />
	</div>
{/if}
