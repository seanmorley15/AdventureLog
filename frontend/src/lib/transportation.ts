import { fetchFormattedLocation, nameAtPoint } from '#lib/map/places.js';
import type { PlaceSearchResult } from '#lib/types.js';

/** One end of a journey. The name is what is shown; the place is what was last found for it. */
export type RouteEnd = {
	name: string;
	code: string;
	place: { name: string; lat: number; lng: number } | null;
};
export type Route = { type: string; from: RouteEnd; to: RouteEnd };

/** What each way of traveling asks for. `service`: the number names a service, not a booking. */
const KINDS: Record<string, { ends: string; number: string | null; service?: boolean }> = {
	plane: { ends: 'transportation.find_airport', number: 'flight_number', service: true },
	train: { ends: 'transportation.find_station', number: 'train_number', service: true },
	bus: { ends: 'transportation.find_stop', number: 'bus_number', service: true },
	boat: { ends: 'transportation.find_port', number: 'boat_number', service: true },
	bike: { ends: 'transportation.find_place', number: null },
	walking: { ends: 'transportation.find_place', number: null }
};
const ANY = { ends: 'transportation.find_place', number: 'reservation', service: false };

const kindOf = (type: string | null | undefined) => KINDS[type ?? ''] ?? ANY;

/** The hint in the From and To fields. */
export const endHint = (type: string) => kindOf(type).ends;

/** Whether the number is a flight, train, bus or ferry number: worth showing next to the type. */
export const isService = (type: string) => Boolean(kindOf(type).service);

/** What the number is called; null when this way of traveling has none and none was entered. */
export function numberLabel(type: string, entered?: string | null): string | null {
	const number = kindOf(type).number ?? (entered ? 'reservation' : null);
	if (!number) return null;
	return number === 'reservation' ? 'lodging.reservation_number' : `transportation.${number}`;
}

export function emptyEnd(): RouteEnd {
	return { name: '', code: '', place: null };
}

export function savedEnd(name: unknown, code: unknown, lat: unknown, lng: unknown): RouteEnd {
	const known = lat !== null && lat !== undefined && lng !== null && lng !== undefined;
	const text = String(name ?? '');
	return {
		name: text,
		code: String(code ?? ''),
		place: known ? { name: text, lat: Number(lat), lng: Number(lng) } : null
	};
}

/** Where an end is on the map. Typing another name lets go of the place that was found. */
export function pinOf(end: RouteEnd): { lat: number; lng: number } | null {
	return end.place && end.place.name === end.name ? end.place : null;
}

/** Airports are searched as such, so that "JFK" or "Hartford" finds one. */
export function endQuery(type: string, text: string): string {
	return type === 'plane' && !/\bair(port|field)\b/i.test(text) ? `${text} Airport` : text;
}

/** The airport code in what was typed ("jfk") or found ("Bradley (BDL)"). */
function airportCode(typed: string, place: PlaceSearchResult): string {
	const text = typed.trim();
	if (/^[a-z]{3}$/i.test(text) || /^[A-Z]{4}$/.test(text)) return text.toUpperCase();
	return `${place.name} ${place.location}`.match(/\(([A-Z]{3,4})\)/)?.[1] ?? '';
}

export function pickedEnd(type: string, typed: string, place: PlaceSearchResult): RouteEnd {
	const name = place.name.slice(0, 200);
	return {
		name,
		code: type === 'plane' ? airportCode(typed, place) : '',
		place: { name, lat: place.lat, lng: place.lng }
	};
}

/** The end at a point on the map, named after what is there. */
export async function endAt(lat: number, lng: number): Promise<RouteEnd> {
	const name = nameAtPoint(await fetchFormattedLocation(lat, lng), lat, lng).slice(0, 200);
	return { name, code: '', place: { name, lat, lng } };
}

/** What a journey is called until it gets a name of its own: "JFK → LHR". */
export function routeName({ type, from, to }: Route): string {
	const codes = type === 'plane' && from.code.trim() && to.code.trim();
	const ends = codes ? [from.code, to.code] : [from.name, to.name];
	const [start, end] = ends.map((text) => text.trim());
	return start && end ? `${start.slice(0, 98)} → ${end.slice(0, 98)}` : '';
}
