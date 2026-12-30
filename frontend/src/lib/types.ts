import { VALID_TIMEZONES } from './dateUtils';
import type { CalendarApiEvent } from '#lib/calendar/types.js';
import type { Schemas } from '#lib/api/index.js';

export type MoneyValue = {
	amount: number | null;
	currency: string | null;
};

/** Who can see a profile and find its owner to share with (#1226). */
export type ProfileVisibility = 'private' | 'signed_in' | 'public';

export type User = {
	pk: number;
	username: string;
	first_name: string | null;
	last_name: string | null;
	date_joined: string | null;
	is_staff: boolean;
	profile_pic: string | null;
	uuid: string;
	profile_visibility: ProfileVisibility;
	/** Mirrors `profile_visibility === 'public'`, for older clients. */
	public_profile: boolean;
	has_password: boolean;
	disable_password: boolean;
	measurement_system: 'metric' | 'imperial';
	default_currency: string;
	date_format?: string;
	map_style: string;
	shared_collection_count?: number;
	pending_collection_invite_count?: number;
	left_shared_collections?: number;
	revoked_collection_invites?: number;
	/** Trip emails (added to a visit, mentioned in comments); in-app notifications are always written. */
	email_trip_notifications?: boolean;
};

export type MediaUsage = {
	total_bytes: number;
	limit_bytes: number | null;
	images_bytes: number;
	attachments_bytes: number;
	activities_bytes: number;
	profile_pics_bytes: number;
	images_files: number;
	attachments_files: number;
	activities_files: number;
	profile_pics_files: number;
};

export type SubscriptionStatus = 'trial' | 'active' | 'canceled' | 'past_due';

export type Subscription = {
	status: SubscriptionStatus;
	stripe_customer_id: string | null;
	stripe_subscription_id: string | null;
	trial_ends_at: string | null;
	current_period_ends_at: string | null;
	cancel_at_period_end: boolean;
};

export type Collaborator = {
	uuid: string;
	username: string;
	first_name: string | null;
	last_name: string | null;
	profile_pic: string | null;
	public_profile?: boolean;
	profile_visibility?: ProfileVisibility;
	is_owner: boolean;
	is_current_user?: boolean;
	role?: CollectionRole;
};

/** `signed_in`: everyone signed in to this server reads the story (#621). */
export type CollectionVisibility = 'private' | 'signed_in' | 'unlisted' | 'public';
/** Who may comment on the published story. Members comment on the plan by role. */
export type CommentAccess = 'off' | 'signed_in' | 'link_holders';
export type CommentThread = 'plan' | 'story';

export type CollectionComment = {
	id: string;
	is_story: boolean;
	parent: string | null;
	day?: string | null;
	day_index: number | null;
	placement?: string | null;
	anchor_label?: string;
	anchor_removed?: boolean;
	body: string;
	created_at: string;
	edited_at: string | null;
	author: {
		name: string;
		username: string | null;
		uuid: string | null;
		profile_pic: string | null;
		can_view_profile?: boolean;
		is_guest: boolean;
	};
	mentions?: string[];
	can_edit: boolean;
	can_delete: boolean;
	replies?: CollectionComment[];
};

export type CommentThreadResponse = {
	thread: CommentThread;
	comment_access: CommentAccess;
	can_post: boolean;
	comments: CollectionComment[];
};

/** `GET /api/notifications/`: one row of the inbox. */
export type NotificationItem = Schemas['Notification'];

export type CommentInboxItem = {
	id: string;
	collection: { id: string; name: string };
	thread: CommentThread;
	day_index: number | null;
	author_name: string;
	author?: {
		name: string;
		username: string | null;
		profile_pic: string | null;
		can_view_profile: boolean;
	};
	excerpt: string;
	created_at: string;
	mentions_me: boolean;
	unread: boolean;
};

export type CollectionActivityEvent = {
	id: string;
	verb:
		| 'day_moved'
		| 'item_moved'
		| 'anchor_changed'
		| 'comment_added'
		| 'member_added'
		| 'member_removed'
		| 'travelers_added';
	actor_name: string;
	actor?: {
		username: string | null;
		profile_pic: string | null;
		can_view_profile: boolean;
	};
	data: Record<string, any>;
	created_at: string;
};
export type CollectionRole = 'owner' | 'editor' | 'viewer';
export type StoryGroup =
	| 'place_details'
	| 'costs'
	| 'reservations'
	| 'attachments'
	| 'lodging_address'
	| 'coordinates'
	| 'gpx'
	| 'note_text'
	| 'checklist_text'
	| 'visit_notes';

/** Who is looking at a collection. `public` readers get the story payload only. */
export type CollectionAudience = {
	role: CollectionRole | 'public';
	is_owner: boolean;
	can_edit: boolean;
	is_member: boolean;
	is_guest: boolean;
};

export type CollectionGuestLink = {
	id: string;
	token: string;
	label: string;
	expires_at: string | null;
	revoked_at: string | null;
	created_at: string;
	is_active: boolean;
};

export type CollectionSharingPerson = {
	uuid: string;
	username: string;
	first_name: string | null;
	last_name: string | null;
	profile_pic?: string | null;
	role: 'editor' | 'viewer';
};

/** The owner's Share sheet state from `/api/collections/<id>/sharing/`. */
export type CollectionSharing = {
	owner: Omit<CollectionSharingPerson, 'role'>;
	members: CollectionSharingPerson[];
	invites: CollectionSharingPerson[];
	guest_links: CollectionGuestLink[];
	visibility: CollectionVisibility;
	story_groups: Record<StoryGroup, boolean>;
	comment_access: CommentAccess;
	share_secret: string;
	allow_public_links: boolean;
	is_admin?: boolean;
};

export type ImageSource = 'upload' | 'google' | 'wikipedia' | 'url' | 'immich';

/** Whom to name with a photo, as its license asks. */
export type PhotoCredit = {
	author: string;
	license: string;
	license_url: string;
	page_url: string;
};

export type ContentImage = {
	id: string;
	image: string;
	is_primary: boolean;
	immich_id: string | null;
	source: ImageSource;
	source_url?: string | null;
	credit?: PhotoCredit | null;
	latitude?: number | null;
	longitude?: number | null;
	content_type?: string;
	object_id?: string;
	/** In a location's gallery: the visit the photo is from; null for the location's own photos. */
	visit?: GalleryVisit | null;
};

export type GalleryVisit = {
	id: string;
	start_date: string | null;
	end_date: string | null;
	timezone: string | null;
};

export type DayImage = ContentImage & {
	content_type: string;
	object_id: string;
};

export type Location = {
	id: string;
	name: string;
	location?: string | null;
	tags?: string[] | null;
	description?: string | null;
	/** The location's own rating, shown while none of its visits is rated. */
	rating?: number | null;
	/** What to show as its rating: the average of the visit ratings you may see, else ``rating``. */
	rating_summary?: RatingSummary;
	price?: number | null;
	price_currency?: string | null;
	link?: string | null;
	images: ContentImage[];
	visits: Visit[];
	collections?: string[] | null;
	latitude: number | null;
	longitude: number | null;
	is_public: boolean;
	created_at?: string | null;
	updated_at?: string | null;
	is_visited?: boolean;
	category: Category | null;
	attachments: Attachment[];
	user: User | null;
	/** True when the signed-in user added the place; who did is never sent. */
	created_by_you?: boolean;
	/** Who added the place; sent only to the owner, members of its collections and the creator. */
	added_by?: Pick<User, 'uuid' | 'username' | 'first_name' | 'last_name' | 'profile_pic'> | null;
	/** Whether the signed-in user may delete it: they own it, or added it and it is still only theirs. */
	can_delete?: boolean;
	/** Whether the signed-in user may change it: they own it, or can edit a collection it is in. Only the owner changes `is_public`. */
	can_edit?: boolean;
	city?: City | null;
	region?: Region | null;
	country?: Country | null;
	trails: Trail[];
	/** On a trip's locations only: who went here on a visit of this trip, and when (``tripVisitState``). */
	trip_visit?: TripVisit;
	/** In a published story only: the visit notes its `visit_notes` group shows, oldest first. */
	visit_notes?: (GalleryVisit & { notes: string })[];
};

/** A trip location's visit state, as the server works it out from the trip's visits. */
export type TripVisit = {
	/** A visit of this trip here counts as visited for you. */
	you: boolean;
	/** The other people it counts for, of those you may see. */
	others: { uuid: string; name: string }[];
	/** The first local date (YYYY-MM-DD) of each counted visit of this trip here, in order. */
	dates: string[];
	/** The ids of those counted visits (among the location's `visits`). */
	visit_ids: string[];
};

export type DuplicateLocationReason = 'similar_name' | 'nearby_coordinates' | 'similar_address';

export type DuplicateLocationMatch = {
	id: string;
	name: string;
	location?: string | null;
	latitude: number | null;
	longitude: number | null;
	category: Category | null;
	/** The owner's uuid. */
	owner: string;
	is_visited: boolean;
	visit_count: number;
	score: number;
	distance_meters: number | null;
	reasons: Array<DuplicateLocationReason | string>;
};

export type Country = {
	id: number;
	name: string;
	country_code: string;
	subregion: string | null;
	flag_url: string;
	capital: string;
	/** The name in the country's own language. */
	native_name?: string | null;
	num_regions: number;
	num_visits: number;
	longitude: number | null;
	latitude: number | null;
};

export type Region = {
	id: string;
	name: string;
	country: string;
	latitude: number | null;
	longitude: number | null;
	num_cities: number;
	country_name: string;
	/** The name in the region's own language. */
	native_name?: string | null;
	/** Set when this region is also a country of its own, whose pages visits are marked from. */
	territory_country_code?: string | null;
	territory_country_name?: string | null;
};

export type City = {
	id: string;
	name: string;
	latitude: number | null;
	longitude: number | null;
	region: string;
	region_name: string;
	country_name: string;
};

export type VisitedRegion = {
	id: number;
	region: string;
	user: string;
	longitude: number | null;
	latitude: number | null;
	name: string;
	/** `auto`: a visit marked it and it goes with the visit. `manual`: marked by hand, stays. */
	source: 'auto' | 'manual';
};

export type VisitedCity = {
	id: number;
	city: string;
	user: string;
	longitude: number | null;
	latitude: number | null;
	name: string;
	/** `auto`: a visit marked it and it goes with the visit. `manual`: marked by hand, stays. */
	source: 'auto' | 'manual';
};

export type Point = {
	lngLat: {
		lat: number;
		lng: number;
	};
	name: string;
	location: string;
	activity_type: string;
};

export type Collection = {
	id: string;
	user: string;
	name: string;
	description: string;
	is_public: boolean;
	visibility?: CollectionVisibility;
	story_groups?: Partial<Record<StoryGroup, boolean>>;
	comment_access?: CommentAccess;
	audience?: CollectionAudience | null;
	allow_public_links?: boolean;
	share_secret?: string;
	story_preview?: boolean;
	locations: Location[];
	location_count?: number;
	created_at?: string | null;
	updated_at?: string | null;
	start_date: string | null;
	end_date: string | null;
	type: 'folder' | 'trip';
	timezone?: string | null; // null: no zone (Q24)
	day_count?: number | null; // Set only for day-based trips
	transportations?: Transportation[];
	notes?: Note[];
	lodging?: Lodging[];
	checklists?: Checklist[];
	is_archived?: boolean;
	shared_with: string[] | undefined;
	collaborators?: Collaborator[];
	link?: string | null;
	primary_image?: ContentImage | null;
	primary_image_id?: string | null;
	itinerary: CollectionItineraryItem[];
	itinerary_days: CollectionItineraryDay[]; // Day metadata (names/descriptions)
	day_activities?: Activity[];
	day_trails?: Trail[];
	day_images?: DayImage[];
	status: 'upcoming' | 'in_progress' | 'completed' | null;
	days_until_start: number | null;
};

export type SlimCollection = {
	id: string;
	user: string;
	name: string;
	description: string;
	is_public: boolean;
	visibility?: CollectionVisibility;
	start_date: string | null;
	end_date: string | null;
	type: 'folder' | 'trip';
	timezone?: string | null; // null: no zone (Q24)
	day_count?: number | null;
	is_archived: boolean;
	link: string | null;
	created_at: string;
	updated_at: string;
	location_images: ContentImage[];
	location_count: number;
	shared_with: string[];
	collaborators?: Collaborator[];
	primary_image?: ContentImage | null;
	status: 'upcoming' | 'in_progress' | 'completed' | null;
	days_until_start: number | null;
	/** The unlisted link's secret; sent only to the owner. */
	share_secret?: string | null;
};

export type GeocodeSearchResult = {
	lat?: string;
	lon?: string;
	category?: string;
	type?: string;
	importance?: number;
	addresstype?: string;
	name?: string;
	display_name?: string;
	provider?: string;
	powered_by?: string;
};

export type Transportation = {
	id: string;
	user: string;
	type: string;
	name: string;
	description: string | null;
	rating: number | null;
	price: number | null;
	price_currency: string | null;
	link: string | null;
	date: string | null; // ISO 8601 date string
	end_date: string | null; // ISO 8601 date string
	start_timezone: string | null;
	end_timezone: string | null;
	flight_number: string | null;
	from_location: string | null;
	to_location: string | null;
	origin_latitude: number | null;
	origin_longitude: number | null;
	destination_latitude: number | null;
	destination_longitude: number | null;
	start_code: string | null; // Could be airport code, station code, etc.
	end_code: string | null; // Could be airport code, station code, etc.
	is_public: boolean;
	distance: number | null; // in kilometers
	collection: Collection | null | string;
	/** The trip's name, for people who belong to it. */
	collection_name: string | null;
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
	images: ContentImage[]; // Array of images associated with the transportation
	attachments: Attachment[]; // Array of attachments associated with the transportation
	travel_duration_minutes?: number | null;
};

export type Note = {
	id: string;
	user: string;
	name: string;
	content: string | null;
	links: string[] | null;
	date: string | null; // ISO 8601 date string
	is_public: boolean;
	is_private?: boolean; // Hidden from the published story
	collection: number | null;
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
};

export type Checklist = {
	id: string;
	user: string;
	name: string;
	items: ChecklistItem[];
	date: string | null; // ISO 8601 date string
	is_public: boolean;
	collection: number | null;
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
};

export type ChecklistItem = {
	id: string;
	user: string;
	name: string;
	is_checked: boolean;
	is_private?: boolean; // Hidden from the published story
	checklist: number;
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
};

export type Background = {
	url: string;
	author?: string;
	location?: string;
};

export type ReverseGeocode = {
	region_id: string | null;
	region: string | null;
	country: string;
	country_id?: string;
	region_visited: boolean;
	city_visited: boolean;
	display_name: string;
	city: string | null;
	city_id: string | null;
	location_name: string;
	provider_used?: string;
	provider?: string;
};

export type Category = {
	id: string;
	name: string;
	display_name: string;
	icon: string;
	user: string;
	num_locations?: number | null;
	/** Someone else's category (from a location you travelled to): shown, never edited or deleted. */
	read_only?: boolean;
};

export type ImmichIntegration = {
	id: string;
	server_url: string;
	api_key: string;
	copy_locally: boolean;
};

export type WandererIntegration = {
	id: string;
	server_url: string;
	api_key?: string;
};

export type EndurainIntegration = {
	id: string;
	server_url: string;
};

export type APIKey = {
	id: string;
	name: string;
	key_prefix: string;
	created_at: string;
	last_used_at: string | null;
};

export type AuthUserSession = {
	id: number;
	user_agent: string;
	ip: string;
	created_at: number;
	is_current: boolean;
	last_seen_at?: number;
};

export type ImmichAlbum = {
	albumName: string;
	description: string;
	albumThumbnailAssetId: string;
	createdAt: string;
	updatedAt: string;
	id: string;
	ownerId: string;
	owner: {
		id: string;
		email: string;
		name: string;
		profileImagePath: string;
		avatarColor: string;
		profileChangedAt: string;
	};
	albumUsers: any[];
	shared: boolean;
	hasSharedLink: boolean;
	startDate: string;
	endDate: string;
	assets: any[];
	assetCount: number;
	isActivityEnabled: boolean;
	order: string;
	lastModifiedAssetTimestamp: string;
};

export type Attachment = {
	id: string;
	file: string;
	extension: string;
	user: string;
	name: string;
	geojson: any | null; // GeoJSON representation of the attachment if the file is a GPX
};

export type Lodging = {
	id: string;
	user: string;
	name: string;
	type: string;
	description: string | null;
	rating: number | null;
	link: string | null;
	check_in: string | null; // ISO 8601 date string
	check_out: string | null; // ISO 8601 date string
	timezone: string | null;
	reservation_number: string | null;
	price: number | null;
	price_currency: string | null;
	latitude: number | null;
	longitude: number | null;
	location: string | null;
	is_public: boolean;
	collection: string | null;
	/** The trip's name, for people who belong to it. */
	collection_name: string | null;
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
	images: ContentImage[]; // Array of images associated with the lodging
	attachments: Attachment[]; // Array of attachments associated with the lodging
};

export type CollectionInvite = {
	id: string;
	collection: string; // UUID of the collection
	name: string; // Name of the collection
	role?: 'editor' | 'viewer'; // What the invite lets you do (the API marks it optional; it defaults to editor)
	created_at: string; // ISO 8601 date string
	collection_owner_username: string; // Username of the collection owner
	collection_user_first_name: string; // First name of the collection user
	collection_user_last_name: string; // Last name of the collection user
};

export type Trail = {
	id: string;
	user: string;
	name: string;
	location: string | null; // UUID of the location, when the trail belongs to a place
	day?: string | null;
	collection?: string | null;
	span_end_index?: number | null;
	day_index?: number | null;
	created_at: string; // ISO 8601 date string
	link?: string | null; // Optional link to the trail
	wanderer_id?: string | null;
	wanderer_author_username?: string | null;
	wanderer_author_domain?: string | null;
	provider: string;
	wanderer_data: WandererTrail | null; // Optional data from Wanderer integration
	wanderer_link: string | null; // Optional link to the Wanderer trail
	geojson?: any | null;
	activity_count?: number; // Activities linked to it; deleting the trail keeps them, unlinked
};

export type StravaActivity = {
	id: string; // Strava's 64-bit number as a string; Endurain's UUID
	name: string;
	type: string;
	sport_type: string;
	distance: number;
	distance_km: number;
	distance_miles: number;
	moving_time: number;
	elapsed_time: number;
	rest_time: number;
	total_elevation_gain: number;
	elevation_loss?: number | null; // Strava reports none; the imported track gives it
	elev_high: number;
	elev_low: number;
	start_date: string; // ISO 8601 format
	start_date_local: string; // ISO 8601 format
	timezone: string;
	timezone_raw: string;
	average_speed: number;
	average_speed_kmh: number;
	average_speed_mph: number;
	max_speed: number;
	max_speed_kmh: number;
	max_speed_mph: number;
	pace_per_km_seconds: number;
	pace_per_mile_seconds: number;
	grade_adjusted_average_speed: number | null;
	average_cadence: number | null;
	average_watts: number | null;
	max_watts: number | null;
	kilojoules: number | null;
	calories: number | null;
	achievement_count: number;
	kudos_count: number;
	comment_count: number;
	pr_count: number;
	gear_id: string | null;
	device_name: string | null;
	external_id?: string | null;
	garmin_attribution?: string | null; // "Garmin [device]" when the data came from Garmin (#895)
	trainer: boolean;
	manual: boolean;
	start_latlng: [number, number] | null; // [latitude, longitude]
	end_latlng: [number, number] | null; // [latitude, longitude]
	export_original: string; // URL
	export_gpx: string; // AdventureLog API path that builds the track as GPX
	visibility: string;
	photo_count: number;
	has_heartrate: boolean;
	flagged: boolean;
	commute: boolean;
	provider?: 'strava' | 'endurain';
};

export type Activity = {
	id: string;
	user: string;
	visit: string | null;
	day?: string | null;
	collection?: string | null;
	day_index?: number | null;
	promoted_activity?: string | null;
	promoted_visit?: string | null;
	promoted_location?: string | null;
	visit_location?: string | null; // the place of the visit this activity was logged on
	day_collection?: string | null; // the trip whose day this activity is on
	trail: string | null;
	gpx_file: string | null;
	geojson: any | undefined; // GeoJSON representation of the activity
	name: string;
	sport_type: string;
	distance: number | null;
	moving_time: string | null; // ISO 8601 duration string
	elapsed_time: string | null; // ISO 8601 duration string
	rest_time: string | null; // ISO 8601 duration string
	elevation_gain: number | null;
	elevation_loss: number | null;
	elev_high: number | null;
	elev_low: number | null;
	start_date: string | null; // ISO 8601 date string
	start_date_local: string | null; // ISO 8601 date string
	timezone: string | null;
	average_speed: number | null;
	max_speed: number | null;
	average_cadence: number | null;
	average_heart_rate: number | null; // bpm
	max_heart_rate: number | null; // bpm
	calories: number | null;
	start_lat: number | null;
	start_lng: number | null;
	end_lat: number | null;
	end_lng: number | null;
	external_service_id: string | null;
	source_attribution?: string | null; // Credit a provider requires, e.g. "Garmin Forerunner 965"
};

/** Where an analyzed value came from: a total the device reported, or worked out from the points. */
export type ActivityValueSource = 'device' | 'computed';

/** What `POST /api/activities/analyze/` reads from a GPX, FIT, TCX, KML or KMZ file. */
export type ActivityAnalysis = {
	/** Meters, seconds ("HH:MM:SS" durations), m/s and bpm. Fields the file lacks are missing. */
	values: Partial<
		Pick<
			Activity,
			| 'name'
			| 'sport_type'
			| 'distance'
			| 'moving_time'
			| 'elapsed_time'
			| 'rest_time'
			| 'elevation_gain'
			| 'elevation_loss'
			| 'elev_high'
			| 'elev_low'
			| 'start_date'
			| 'average_speed'
			| 'max_speed'
			| 'average_cadence'
			| 'average_heart_rate'
			| 'max_heart_rate'
			| 'calories'
			| 'start_lat'
			| 'start_lng'
			| 'end_lat'
			| 'end_lng'
		>
	>;
	sources: Record<string, ActivityValueSource>;
	format: 'gpx' | 'fit' | 'tcx' | 'kml';
	point_count: number;
	has_timestamps: boolean;
	has_elevation: boolean;
	utc_offset_minutes: number | null;
	warnings: ('no_timestamps' | 'no_elevation')[];
	geojson: any | null;
};

/** A person who was on a visit, or who could be named as one, as the API sends them. */
export type TravelerSummary = Schemas['Traveler'];

/** Anyone shown or picked as a traveler: a traveler, a candidate, or a trip collaborator. */
export type TravelerLike = Pick<TravelerSummary, 'uuid' | 'username'> & {
	first_name?: string | null;
	last_name?: string | null;
	profile_pic?: string | null;
};

export type RatingSummary = {
	/** Out of 5, to one decimal place; null when nothing is rated. */
	average: number | null;
	/** How many rated visits the average is of; 0 when it is the location's own rating. */
	count: number;
	source: 'visits' | 'location' | null;
};

export type Visit = {
	id: string;
	start_date: string;
	end_date: string;
	notes: string;
	/** 0–5, shared by its travelers; null when not rated. */
	rating?: number | null;
	/** What it cost (a decimal string), in ``cost_currency``; null when not recorded. */
	cost?: string | number | null;
	cost_currency?: string | null;
	timezone: string | null;
	activities: Activity[];
	/** Its photos; its travelers and the location owner add them. */
	images?: ContentImage[];
	attachments?: Attachment[];
	/** Left out when the viewer may not see who was there. */
	travelers?: TravelerSummary[];
	/** It has started and you were on it: whether it counts as visited for you. */
	you_went: boolean;
	location: string;
	/** The trip it was marked visited from, or null. */
	collection: string | null;
	/** That trip's name, on a location's visits, when you are in it and it still holds the location. */
	collection_name: string | null;
	created_at: string;
	updated_at: string;
};

export type TransportationVisit = {
	id: string;
	start_date: string;
	end_date: string;
	notes: string;
	start_timezone: string;
	end_timezone: string;
	activities?: Activity[];
};

export type WandererAuthor = {
	id: string;
	username?: string;
	preferred_username?: string;
	domain?: string;
};

export type WandererTrail = {
	id: string;
	name: string;
	distance: number;
	duration: number;
	elevation_gain: number;
	elevation_loss: number;
	author: string;
	expand?: {
		author?: WandererAuthor;
	};
	category: string;
	collectionId: string;
	collectionName: string;
	created: string; // ISO 8601 date string
	date: string;
	description: string;
	difficulty: string;
	external_id: string;
	external_provider: string;
	gpx: string;
	iri: string;
	lat: number;
	like_count: number;
	location: string;
	lon: number;
	photos: string[];
	public: boolean;
	tags: string[];
	thumbnail: number;
	updated: string; // ISO 8601 date string
	waypoints: string[];
};

export type Pin = {
	id: string;
	name: string;
	latitude: string;
	longitude: string;
	is_visited?: boolean;
	category: Category | null;
};

export type Recommendation = {
	id: string;
	external_id: string;
	place_id: string | null;
	source: 'google' | 'osm';
	/** Every provider that reported this place. */
	sources: ('google' | 'osm')[];
	category: string;
	name: string;
	description: string | null;
	latitude: number;
	longitude: number;
	address: string | null;
	distance_km: number | null;
	rating: number | null;
	review_count: number | null;
	/** 0 (free) to 4 (very expensive). */
	price_level: number | null;
	types: string[];
	primary_type: string | null;
	business_status: string | null;
	is_open_now: boolean | null;
	opening_hours: string[] | null;
	phone_number: string | null;
	website: string | null;
	google_maps_url: string | null;
	photos: string[];
	/** By photo address. */
	photo_credits: Record<string, PhotoCredit>;
	is_verified: boolean;
	quality_score: number;
	// OSM-specific fields
	osm_type?: string | null;
	osm_id?: string | null;
	wikipedia?: string | null;
	wikidata?: string | null;
	stars?: string | null;
	cuisine?: string | null;
};

export type RecommendationResponse = {
	count: number;
	category: string;
	results: Recommendation[];
	sources_used: {
		google: number;
		osm: number;
		merged: number;
	};
	warnings: string[];
};

export type PlaceSearchResult = {
	id: string;
	name: string;
	lat: number;
	lng: number;
	location: string;
	type?: string;
	category?: string;
	types?: string[];
	rating?: number | null;
	review_count?: number | null;
	photos?: string[];
	photo_credits?: Record<string, PhotoCredit>;
	opening_hours?: string[] | null;
	description?: string | null;
	website?: string | null;
	phone_number?: string | null;
	place_id?: string | null;
	osm_id?: string | null;
	google_maps_url?: string | null;
	powered_by?: string;
	provider?: string;
};

export type MapImagePinSelection = {
	kind: 'image';
	imageId: string;
	imageUrl: string;
	source: ImageSource;
	isPrimary: boolean;
	parentType: string;
	parentId: string;
	parentName: string;
};

export type MapSelection =
	| { kind: 'pin'; pinId: string }
	| { kind: 'place'; place: PlaceSearchResult }
	| { kind: 'recommendation'; item: Recommendation }
	| MapImagePinSelection;

export type MapSearchMode = 'my' | 'places' | 'nearby';

export type CollectionItineraryDay = {
	id: string;
	collection: string; // UUID of the collection
	index?: number | null; // 1-based position in a day-based trip
	date: string | null; // ISO 8601 date string (YYYY-MM-DD); null for unanchored day-based trips
	name: string | null; // Optional custom name for the day
	description: string | null; // Optional description for the day
	created_at: string; // ISO 8601 date string
	updated_at: string; // ISO 8601 date string
};

export type CollectionItineraryLinkedItem = {
	id: string;
	type: string; // Content type model name (location, lodging, ...)
};

export type CollectionItineraryItem = {
	id: string;
	collection: string; // UUID of the collection
	content_type: string | number; // Model name, or a numeric ContentType PK from older payloads
	object_id: string; // UUID of the referenced object
	object_name?: string; // Content type model name
	item?: CollectionItineraryLinkedItem | null; // Slim reference to the linked object
	date: string | null; // ISO 8601 date string
	is_global?: boolean; // Trip-wide item (no specific date)
	order: number; // Manual order within a day
	day?: string | null; // UUID of the itinerary day (day-based trips)
	day_index?: number | null;
	span_end_index?: number | null; // Last day covered by a spanning placement
	is_optional?: boolean;
	start_time?: string | null; // HH:MM:SS
	end_time?: string | null;
	timezone?: string | null;
	logged_visit?: string | null; // UUID of the visit created by Log visit
	created_at: string; // ISO 8601 date string
	updated_at?: string;
	start_datetime: string | null; // Computed property - ISO 8601 date string
	end_datetime: string | null; // Computed property - ISO 8601 date string
};

export type DayPlanState = {
	collection: {
		id: string;
		start_date: string | null;
		end_date: string | null;
		timezone: string;
		day_count: number | null;
		updated_at: string;
	};
	itinerary: CollectionItineraryItem[];
	itinerary_days: CollectionItineraryDay[];
	lodging: Lodging[];
	transportations: Transportation[];
	day_activities?: Activity[];
	day_trails?: Trail[];
	day_images?: DayImage[];
	/** Day changes: the new day (insert, duplicate) and the records the change moved. */
	day?: string;
	moved?: MovedRecord[];
};

/** A booking or visit a day change moved; dates are local dates in the record's own zone. */
export type MovedRecord = {
	kind: 'lodging' | 'transportation' | 'visit';
	id: string;
	name: string;
	before: string;
	after: string;
};

export type ActivityRecord = {
	metric_key: string;
	metric_value: number;
	activity_id: string;
	activity_name: string | null;
	sport_type: string | null;
	start_date: string | null;
	location_id: string | null;
	location_name: string | null;
};

export type UserStats = {
	location_count: number;
	visited_location_count: number;
	trips_count: number;
	visited_country_count: number;
	total_countries: number;
	visited_region_count: number;
	total_regions: number;
	visited_city_count: number;
	total_cities: number;
	activities_overall: {
		total_count: number;
		total_distance: number;
		total_moving_time: number;
		total_elevation_gain: number;
		total_elevation_loss: number;
		total_calories: number;
		record_holders: {
			max_distance: ActivityRecord | null;
			max_speed: ActivityRecord | null;
			max_elevation_gain: ActivityRecord | null;
			max_calories: ActivityRecord | null;
		};
	};
	activity_count: number;
	activity_distance: number;
	activity_moving_time: number;
	activity_elevation: number;
};

export type DashboardData = {
	stats: UserStats | null;
	recent_locations: Location[];
	upcoming_trips: SlimCollection[];
	active_trip: SlimCollection | null;
	/** What the active trip has planned today. */
	today_events: CalendarApiEvent[];
	/** The trip that ended last, for its first two weeks at home. */
	recent_trip: SlimCollection | null;
	upcoming_events: CalendarApiEvent[];
	invite_count: number;
};
