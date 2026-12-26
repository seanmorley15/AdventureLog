export type CalendarEventType =
	| 'visit'
	| 'transportation'
	| 'lodging'
	| 'collection'
	| 'note'
	| 'checklist'
	| 'stop'
	| 'activity'
	| 'location';

// 'trip' is a collection calendar's: every event drawn in the trip's zone (#1458).
export type CalendarTimezoneMode = 'event' | 'local' | 'trip';

export type CalendarApiEvent = {
	id: string;
	type: CalendarEventType;
	title: string;
	start: string;
	end: string;
	all_day: boolean;
	timezone: string | null;
	// The zone the event ends in: a journey's arrival zone, else the same as ``timezone``.
	end_timezone?: string | null;
	color: string;
	icon: string;
	category: string;
	location_label: string;
	description: string;
	url: string;
	resource_id: string;
	collection_id: string | null;
	collection_name: string | null;
};

export type CalendarExtendedProps = {
	type: CalendarEventType;
	adventureId?: string;
	adventureName: string;
	category: string;
	icon: string;
	timezone: string;
	timezoneUsed?: string;
	timezoneLabel?: string;
	timezoneMode?: CalendarTimezoneMode;
	isAllDay: boolean;
	formattedStart: string;
	/** The start's time and zone, without the day. None for an all-day event. */
	formattedTime?: string;
	formattedEnd: string;
	// The time-grid block's label when its end is on another clock than its start.
	gridTimeText?: string;
	location?: string;
	description?: string;
	route?: string;
	checkoutDate?: string | null;
	url?: string;
	resourceId?: string;
	collectionId?: string | null;
	collectionName?: string | null;
};

export type CalendarDisplayEvent = {
	id: string;
	start: string;
	end: string;
	title: string;
	backgroundColor?: string;
	borderColor?: string;
	extendedProps: CalendarExtendedProps;
};

export type CalendarEventFilters = {
	search: string;
	types: Set<CalendarEventType>;
};

export type CalendarStats = {
	total: number;
	byType: Record<CalendarEventType, number>;
	upcoming: number;
	thisMonth: number;
};

export type CalendarViewMode = 'dayGridMonth' | 'timeGridWeek' | 'agenda';
