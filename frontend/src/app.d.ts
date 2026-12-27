/// <reference types="unplugin-icons/types/svelte" />

// See https://kit.svelte.dev/docs/types#app
// for information about these interfaces
declare global {
	namespace App {
		interface Error {
			message: string;
			/** A short reference the person can quote; the same id is in the server log. */
			errorId?: string;
		}
		interface Locals {
			user: {
				pk: number;
				username: string;
				first_name: string | null;
				last_name: string | null;
				email: string | null;
				date_joined: string | null;
				is_staff: boolean;
				profile_pic: string | null;
				uuid: string;
				profile_visibility: 'private' | 'signed_in' | 'public';
				public_profile: boolean;
				has_password: boolean;
				disable_password: boolean;
				measurement_system: 'metric' | 'imperial';
				default_currency: string;
				date_format?: string;
				map_style: string;
			} | null;
			subscription: {
				status: 'trial' | 'active' | 'canceled' | 'past_due';
				stripe_subscription_id: string | null;
				trial_ends_at: string | null;
				current_period_ends_at: string | null;
				cancel_at_period_end: boolean;
			} | null;
			hasAccess: boolean;
			cloudMode: boolean;
			/** Navbar badges, read from /api/account/ with the rest of the session. */
			pendingInviteCount?: number;
			unreadCommentCount?: number;
			unreadNotificationCount?: number;
			locale: string;
		}
		// interface PageData {}
		interface PageState {
			/** Set while the location drawer is open; see location-drawer.svelte.ts. */
			locationDrawer?: { id: string; hash: string };
			/** Set while the bottom sheet on the map page is open, so Back closes it. */
			mapSheet?: boolean;
		}
		// interface Platform {}
	}
}

export {};
