import { writable } from 'svelte/store';

/**
 * A button on a toast, such as Undo. `onExpire` runs once if the toast goes away without the
 * button being pressed (it timed out or was closed), and never after `run`: a caller can hold
 * back a change until then, and Undo simply drops it.
 */
export type ToastAction = {
	label: string;
	run: () => void | Promise<void>;
	onExpire?: () => void;
};

export const toasts = writable<
	{ type: any; message: any; id: number; duration: number; action?: ToastAction }[]
>([]);

/** A counter, not Date.now(): two toasts added in the same millisecond must not share an id. */
let nextId = 0;

/** A toast with an action stays up longer, so there is time to press it. */
const ACTION_DURATION = 8000;

/** `onExpire` callbacks of toasts still showing, by toast id. */
const pendingExpiry = new Map<number, () => void>();

export const addToast = (
	type: any,
	message: any,
	duration?: number,
	action?: ToastAction
): number => {
	const id = ++nextId;
	const shown = duration ?? (action ? ACTION_DURATION : 5000);
	if (action?.onExpire) pendingExpiry.set(id, action.onExpire);
	toasts.update((currentToasts) => {
		return [...currentToasts, { type, message, id, duration: shown, action }];
	});
	setTimeout(() => {
		removeToast(id);
	}, shown);
	return id;
};

/** Close a toast. If it carried an action that was not pressed, its `onExpire` runs now. */
export const removeToast = (id: number) => {
	const onExpire = pendingExpiry.get(id);
	pendingExpiry.delete(id);
	toasts.update((currentToasts) => {
		return currentToasts.filter((toast) => toast.id !== id);
	});
	onExpire?.();
};

/** Press a toast's action: the toast closes and its `onExpire` will not run. */
export const runToastAction = async (id: number) => {
	let action: ToastAction | undefined;
	toasts.update((currentToasts) => {
		action = currentToasts.find((toast) => toast.id === id)?.action;
		return currentToasts.filter((toast) => toast.id !== id);
	});
	pendingExpiry.delete(id);
	if (!action) return;
	try {
		await action.run();
	} catch {
		// The action reports its own failure.
	}
};
