import { writable } from 'svelte/store';

export type ToastAction = { label: string; run: () => void | Promise<void> };

export const toasts = writable<
	{ type: any; message: any; id: number; duration: number; action?: ToastAction }[]
>([]);

/** A counter, not Date.now(): two toasts added in the same millisecond must not share an id. */
let nextId = 0;

/** A toast with an action stays up longer, so there is time to press it. */
const ACTION_DURATION = 8000;

export const addToast = (type: any, message: any, duration?: number, action?: ToastAction) => {
	const id = ++nextId;
	const shown = duration ?? (action ? ACTION_DURATION : 5000);
	toasts.update((currentToasts) => {
		return [...currentToasts, { type, message, id, duration: shown, action }];
	});
	setTimeout(() => {
		removeToast(id);
	}, shown);
};

export const removeToast = (id: number) => {
	toasts.update((currentToasts) => {
		return currentToasts.filter((toast) => toast.id !== id);
	});
};
