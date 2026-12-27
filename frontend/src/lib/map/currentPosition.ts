import { get } from 'svelte/store';
import { t } from 'svelte-i18n';
import { addToast } from '#lib/toasts.js';

/** Where the device is; null, after saying why, when it cannot tell. */
export function currentPosition(): Promise<{ lat: number; lng: number } | null> {
	const failed = (key: string) => {
		addToast('warning', get(t)(key));
		return null;
	};
	return new Promise((resolve) => {
		if (!('geolocation' in navigator)) return resolve(failed('map.location_unavailable'));
		navigator.geolocation.getCurrentPosition(
			({ coords }) => resolve({ lat: coords.latitude, lng: coords.longitude }),
			(error) =>
				resolve(
					failed(
						error.code === error.PERMISSION_DENIED
							? 'map.location_blocked'
							: 'map.location_unavailable'
					)
				)
		);
	});
}
