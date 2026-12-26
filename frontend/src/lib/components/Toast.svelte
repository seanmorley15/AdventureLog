<!--
	Short messages about what just happened, under the navbar: at the right on wide screens, across
	the screen on phones, where the bottom is for controls.
-->
<script lang="ts">
	import { onMount, type Component } from 'svelte';
	import { flip } from 'svelte/animate';
	import { prefersReducedMotion } from 'svelte/motion';
	import { fade, fly } from 'svelte/transition';
	import { t } from 'svelte-i18n';
	import { holdToasts, releaseToasts, removeToast, runToastAction, toasts } from '#lib/toasts.js';
	import Alert from '~icons/mdi/alert-outline';
	import AlertCircle from '~icons/mdi/alert-circle-outline';
	import Check from '~icons/mdi/check';
	import Close from '~icons/mdi/close';
	import Information from '~icons/mdi/information-outline';

	// Whole class names, so Tailwind generates them.
	const LOOKS: Record<string, { icon: Component<any>; tile: string; wash: string }> = {
		success: { icon: Check, tile: 'bg-success/15 text-success', wash: 'from-success/15' },
		error: { icon: AlertCircle, tile: 'bg-error/15 text-error', wash: 'from-error/15' },
		warning: { icon: Alert, tile: 'bg-warning/20 text-warning', wash: 'from-warning/20' },
		info: { icon: Information, tile: 'bg-info/15 text-info', wash: 'from-info/15' }
	};

	const time = $derived(prefersReducedMotion.current ? 0 : 200);

	let container: HTMLDivElement | undefined = $state();
	let inDialog = $state(false);

	/**
	 * A dialog opened with showModal() sits in the browser's top layer, above every z-index,
	 * and makes the rest of the page inert. While one is open the toasts live inside it, so
	 * they stay visible and their close button still works; they move back out when it closes.
	 */
	function topModalDialog(): HTMLDialogElement | null {
		const open = document.querySelectorAll<HTMLDialogElement>('dialog[open]');
		for (let i = open.length - 1; i >= 0; i--) {
			try {
				if (open[i].matches(':modal')) return open[i];
			} catch {
				return null; // a browser without :modal keeps the old behaviour
			}
		}
		return null;
	}

	function placeContainer() {
		if (!container) return;
		const dialog = topModalDialog();
		const host = dialog ?? document.body;
		inDialog = !!dialog;
		if (container.parentElement !== host) host.appendChild(container);
	}

	$effect(() => {
		$toasts;
		placeContainer();
	});

	onMount(() => {
		// Dialogs open, close and unmount without telling us; follow them while toasts show.
		const observer = new MutationObserver(() => {
			if ($toasts.length > 0 || !container?.isConnected) placeContainer();
		});
		observer.observe(document.body, {
			subtree: true,
			childList: true,
			attributes: true,
			attributeFilter: ['open']
		});
		return () => {
			observer.disconnect();
			container?.remove();
		};
	});
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
	bind:this={container}
	class={[
		'pointer-events-none fixed start-3 end-3 z-[9999] flex flex-col gap-2 sm:start-auto sm:end-4 sm:w-96',
		inDialog ? 'top-3' : 'top-[calc(var(--navbar-height)+0.5rem)]'
	]}
	aria-live="polite"
	onpointerenter={(event) => event.pointerType === 'mouse' && holdToasts()}
	onpointerleave={(event) => event.pointerType === 'mouse' && releaseToasts()}
	onfocusin={holdToasts}
	onfocusout={releaseToasts}
>
	{#each $toasts as { type, message, id, action } (id)}
		{@const look = LOOKS[type] ?? LOOKS.info}
		<div
			class="pointer-events-auto overflow-hidden rounded-2xl border border-base-300 bg-base-100 text-base-content shadow-xl"
			role={type === 'error' ? 'alert' : undefined}
			in:fly={{ y: -16, duration: time }}
			out:fade={{ duration: time / 2 }}
			animate:flip={{ duration: time }}
		>
			<div
				class={[
					'flex items-center gap-3 bg-gradient-to-r rtl:bg-gradient-to-l to-transparent to-60% p-2.5',
					look.wash
				]}
			>
				<div class={['shrink-0 rounded-xl p-2', look.tile]}>
					<look.icon class="h-5 w-5" aria-hidden="true" />
				</div>
				<p class="min-w-0 flex-1 text-sm font-medium wrap-anywhere">{message}</p>
				{#if action}
					<button
						type="button"
						class="btn shrink-0 btn-outline btn-sm"
						onclick={() => void runToastAction(id)}
					>
						{action.label}
					</button>
				{/if}
				<button
					type="button"
					class="btn btn-square shrink-0 btn-ghost btn-sm"
					aria-label={$t('about.close')}
					onclick={() => removeToast(id)}
				>
					<Close class="h-4 w-4" />
				</button>
			</div>
		</div>
	{/each}
</div>
