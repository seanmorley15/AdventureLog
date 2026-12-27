import { get, writable } from 'svelte/store';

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

type Toast = { type: any; message: any; id: number; duration: number; action?: ToastAction };

export const toasts = writable<Toast[]>([]);

/** A counter, not Date.now(): two toasts added in the same millisecond must not share an id. */
let nextId = 0;

/** A toast with an action stays up longer, so there is time to press it. */
const ACTION_DURATION = 8000;
/** So does a failure, which usually takes longer to read. */
const ERROR_DURATION = 8000;
/** What is left after someone stops pointing at the toasts. */
const RELEASED_DURATION = 3000;
/** More than this many cover the page. */
const MOST_SHOWN = 3;

/** `onExpire` callbacks of toasts still showing, by toast id. */
const pendingExpiry = new Map<number, () => void>();

const timers = new Map<number, ReturnType<typeof setTimeout>>();

function closeIn(id: number, ms: number) {
	clearTimeout(timers.get(id));
	timers.set(
		id,
		setTimeout(() => removeToast(id), ms)
	);
}

function stopTimer(id: number) {
	clearTimeout(timers.get(id));
	timers.delete(id);
}

/** Keep every toast up while someone points at them or has the keyboard in them. */
export function holdToasts() {
	for (const { id } of get(toasts)) stopTimer(id);
}

export function releaseToasts() {
	for (const { id } of get(toasts)) closeIn(id, RELEASED_DURATION);
}

export const addToast = (
	type: any,
	message: any,
	duration?: number,
	action?: ToastAction
): number => {
	const shown = duration ?? (action ? ACTION_DURATION : type === 'error' ? ERROR_DURATION : 5000);
	const showing = get(toasts);

	// The same message again stays up longer instead of stacking.
	const same = showing.find(
		(toast) => !action && !toast.action && toast.type === type && toast.message === message
	);
	if (same) {
		closeIn(same.id, shown);
		return same.id;
	}
	// One that still offers Undo is never pushed out.
	if (showing.length >= MOST_SHOWN) {
		const oldest = showing.find((toast) => !toast.action);
		if (oldest) removeToast(oldest.id);
	}

	const id = ++nextId;
	if (action?.onExpire) pendingExpiry.set(id, action.onExpire);
	toasts.update((currentToasts) => {
		return [...currentToasts, { type, message, id, duration: shown, action }];
	});
	closeIn(id, shown);
	return id;
};

/** Close a toast. If it carried an action that was not pressed, its `onExpire` runs now. */
export const removeToast = (id: number) => {
	stopTimer(id);
	const onExpire = pendingExpiry.get(id);
	pendingExpiry.delete(id);
	toasts.update((currentToasts) => {
		return currentToasts.filter((toast) => toast.id !== id);
	});
	onExpire?.();
};

/** Press a toast's action: the toast closes and its `onExpire` will not run. */
export const runToastAction = async (id: number) => {
	stopTimer(id);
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
