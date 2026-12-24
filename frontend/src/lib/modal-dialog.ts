import type { Attachment } from 'svelte/attachments';

/**
 * Opens a `<dialog>` above the page, whatever it is nested in, and calls `onClose` when Escape or the
 * browser asks to close it. Pair it with `onkeydown={stopEscape}`.
 */
export function openModal(onClose: () => void): Attachment<HTMLDialogElement> {
	return (node) => {
		// `cancel` and `close` also come from file pickers and dialogs inside this one.
		const oncancel = (event: Event) => {
			// The browser may refuse to keep a repeated cancel open: its `close` follows.
			if (event.target !== node || !event.cancelable) return;
			event.preventDefault();
			onClose();
		};
		const onclose = (event: Event) => {
			if (event.target === node) onClose();
		};
		node.addEventListener('cancel', oncancel);
		node.addEventListener('close', onclose);
		if (!node.open) node.showModal();
		return () => {
			node.removeEventListener('cancel', oncancel);
			node.removeEventListener('close', onclose);
			if (node.open) node.close();
		};
	};
}

/** Keeps Escape from the key handlers of an editor this dialog is opened from; the browser still closes it. */
export function stopEscape(event: KeyboardEvent) {
	if (event.key === 'Escape') event.stopPropagation();
}
