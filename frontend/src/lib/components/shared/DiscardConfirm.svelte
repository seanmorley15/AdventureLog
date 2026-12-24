<!--
	"Discard changes?" for an editor. Put it last inside the editor's `.modal-box` (which needs
	`relative` and a tabindex), route every way of closing through it, and make the rest `inert` while
	`open`.
-->
<script lang="ts">
	import { tick } from 'svelte';
	import { t } from 'svelte-i18n';

	interface Props {
		/** True while the question shows. */
		open?: boolean;
		isDirty: () => boolean;
		onClose: () => void;
		onKeep?: () => void;
		body?: string;
	}

	let {
		open = $bindable(false),
		isDirty,
		onClose,
		onKeep,
		body = $t('adventures.discard_unsaved_body')
	}: Props = $props();

	let keepButton: HTMLButtonElement | null = $state(null);
	let discardButton: HTMLButtonElement | null = $state(null);
	let focusBefore: HTMLElement | null = null;

	/** Closes, or asks first when there are unsaved edits. */
	export async function requestClose() {
		if (open) return;
		if (!isDirty()) {
			onClose();
			return;
		}
		focusBefore = document.activeElement as HTMLElement | null;
		open = true;
		await tick();
		keepButton?.focus();
	}

	// Back to where the user was, or to the box, so focus never drops to the page.
	async function keepEditing() {
		const box = keepButton?.closest<HTMLElement>('.modal-box');
		const target = focusBefore;
		focusBefore = null;
		open = false;
		onKeep?.();
		// The form stays inert, and cannot take focus, until the question is gone from the DOM.
		await tick();
		if (target?.isConnected && target !== document.body) target.focus();
		else box?.focus();
	}

	function handleEscape() {
		if (open) void keepEditing();
		else void requestClose();
	}

	/** The box's keydown. Focus stays in the box, so Escape is handled here and not as a cancel. */
	export function handleKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			event.preventDefault();
			event.stopPropagation();
			handleEscape();
		} else if (event.key === 'Tab' && open) {
			// The two buttons are the only stops while the question shows.
			event.preventDefault();
			(document.activeElement === keepButton ? discardButton : keepButton)?.focus();
		}
	}

	/** The dialog's cancel: Escape with focus on the page. */
	export function handleCancel(event: Event) {
		// A closed file picker inside the editor sends one too.
		if (event.target !== event.currentTarget) return;
		// The browser may refuse to keep a repeated cancel open: then close for real.
		if (!event.cancelable) {
			onClose();
			return;
		}
		event.preventDefault();
		handleEscape();
	}
</script>

{#if open}
	<div
		class="absolute inset-0 z-50 flex items-center justify-center bg-base-300/70 p-4 backdrop-blur-xs"
	>
		<div
			class="card w-full max-w-sm bg-base-100 border border-base-300 shadow-2xl"
			role="alertdialog"
			aria-modal="true"
			aria-labelledby="discard-changes-title"
			aria-describedby="discard-changes-body"
		>
			<div class="card-body gap-3">
				<h2 id="discard-changes-title" class="card-title">
					{$t('adventures.discard_changes_title')}
				</h2>
				<p id="discard-changes-body" class="text-base-content/80">{body}</p>
				<div class="card-actions justify-end">
					<button
						bind:this={keepButton}
						type="button"
						class="btn btn-outline"
						onclick={keepEditing}
					>
						{$t('adventures.keep_editing')}
					</button>
					<button bind:this={discardButton} type="button" class="btn btn-error" onclick={onClose}>
						{$t('adventures.discard')}
					</button>
				</div>
			</div>
		</div>
	</div>
{/if}
