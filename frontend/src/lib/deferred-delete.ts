import { SvelteSet } from 'svelte/reactivity';
import { addToast, removeToast } from './toasts.js';

/**
 * Delete with Undo: the item is hidden at once and an Undo toast shows. The DELETE goes out
 * only when the toast goes away without Undo, or when `flush` runs (the component unmounts or
 * the page is left), so a hidden item never comes back on its own. Undo just shows it again.
 *
 * Lists that can be replaced by server data meanwhile (a refetch still has the item) filter
 * with `isHidden`, which is reactive and stays true until the DELETE has settled.
 */
export type DeferredDeleteOptions<T extends { id: string }> = {
	url: (item: T) => string;
	/** Take the item out of view, and return how to put it back. */
	hide: (item: T) => () => void;
	/** Runs after the server deleted it. */
	onDeleted?: (item: T) => void;
	message: () => string;
	undoLabel: () => string;
	failedMessage: () => string;
};

/**
 * Ids hidden from view: waiting for their toast, or with their DELETE in flight. Shared by every
 * caller, so a list drawn by several components (a trail spanning trip days) hides it in all of them.
 */
const hidden = new SvelteSet<string>();

export function deferredDelete<T extends { id: string }>(options: DeferredDeleteOptions<T>) {
	/** Waiting for their toast, by id. */
	const pending = new Map<string, { item: T; restore: () => void; toastId: number }>();

	async function send(id: string) {
		const entry = pending.get(id);
		if (!entry) return;
		pending.delete(id);
		try {
			// keepalive: the request still goes out when this runs as the page unloads.
			const res = await fetch(options.url(entry.item), { method: 'DELETE', keepalive: true });
			if (res.status !== 204 && res.status !== 404) throw new Error(`DELETE ${res.status}`);
			options.onDeleted?.(entry.item);
			hidden.delete(id);
		} catch (error) {
			console.error('Delete failed:', error);
			hidden.delete(id);
			entry.restore();
			addToast('error', options.failedMessage());
		}
	}

	function undo(id: string) {
		const entry = pending.get(id);
		if (!entry) return;
		pending.delete(id);
		hidden.delete(id);
		entry.restore();
	}

	/** Hide the item and offer Undo; the DELETE waits for the toast. */
	function remove(item: T) {
		if (hidden.has(item.id)) return;
		hidden.add(item.id);
		const restore = options.hide(item);
		const toastId = addToast('success', options.message(), undefined, {
			label: options.undoLabel(),
			run: () => undo(item.id),
			onExpire: () => void send(item.id)
		});
		pending.set(item.id, { item, restore, toastId });
	}

	/** Send every held-back DELETE now. */
	function flush() {
		for (const { toastId } of [...pending.values()]) removeToast(toastId);
	}

	/** For onMount: flush when the page is left, and when the component goes. */
	function listen() {
		window.addEventListener('pagehide', flush);
		return () => {
			window.removeEventListener('pagehide', flush);
			flush();
		};
	}

	/** Whether the item is hidden: deleted with Undo still showing, or with its DELETE in flight. */
	function isHidden(id: string) {
		return hidden.has(id);
	}

	return { remove, flush, listen, isHidden };
}

/** Hide `item` from a list held in `get`/`set`; the returned function puts it back where it was. */
export function hideFromList<T extends { id: string }>(
	item: T,
	get: () => T[],
	set: (list: T[]) => void
): () => void {
	const index = get().findIndex((existing) => existing.id === item.id);
	set(get().filter((existing) => existing.id !== item.id));
	return () => {
		const list = get();
		if (index < 0 || list.some((existing) => existing.id === item.id)) return;
		const next = [...list];
		next.splice(Math.min(index, next.length), 0, item);
		set(next);
	};
}
