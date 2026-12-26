<script lang="ts">
	import { isRightToLeft } from '#lib/i18n-locales.js';
	import { prefersReducedMotion } from 'svelte/motion';
	import { preloadData } from '$app/navigation';
	import { tick } from 'svelte';
	import { fly, fade } from 'svelte/transition';
	import { t } from 'svelte-i18n';
	import {
		closeLocationDrawer,
		currentDrawerTarget,
		openLocationHref,
		type LocationDrawerTarget
	} from '#lib/location-drawer.svelte.js';
	import { PullToClose } from '#lib/utils/pullToClose.svelte.js';
	import Close from '~icons/mdi/close';
	import OpenInNew from '~icons/mdi/open-in-new';
	import type { PageData as LocationPageData } from '../../../routes/locations/[id]/$types';

	let target = $derived(currentDrawerTarget());
	// It still shows the location while it slides away.
	let lastTarget: LocationDrawerTarget | null = null;
	let shown = $derived((lastTarget = target ?? lastTarget));

	async function loadLocation(id: string, hash: string) {
		// SvelteKit keeps the last preload for a URL, so a unique query makes every open read fresh data.
		const [result, pageModule] = await Promise.all([
			preloadData(`/locations/${id}?fresh=${Date.now()}${hash}`),
			import('../../../routes/locations/[id]/+page.svelte')
		]);
		// preloadData is untyped; this route's load fills the location page's data.
		const page =
			result.type === 'loaded'
				? { type: 'loaded' as const, data: result.data as LocationPageData }
				: { type: result.type };
		return [page, pageModule] as const;
	}

	const PHONE = '(max-width: 767px)';
	/** Up from the bottom on a phone, in from the side elsewhere. */
	const slide = () => ({
		...(window.matchMedia(PHONE).matches
			? { y: '100%' }
			: { x: isRightToLeft() ? '-110%' : '110%' }),
		opacity: 1,
		duration: prefersReducedMotion.current ? 0 : 280
	});

	// On a phone the bar at the top pulls the sheet down, and far enough closes it.
	const pull = new PullToClose(closeLocationDrawer, () => window.matchMedia(PHONE).matches);

	let dialogEl: HTMLDivElement | undefined = $state();
	let opener: HTMLElement | null = null;

	// Move focus into the drawer when it opens and give it back to where it came from on close.
	let isOpen = $derived(!!target);
	$effect(() => {
		if (isOpen) {
			pull.pulled = 0;
			opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
			tick().then(() => dialogEl?.focus());
			return () => {
				if (opener?.isConnected) opener.focus();
				opener = null;
			};
		}
	});

	const FOCUSABLE =
		'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

	function trapTab(event: KeyboardEvent) {
		if (!dialogEl) return;
		const items = Array.from(dialogEl.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
			(el) => el.offsetParent !== null
		);
		if (items.length === 0) {
			event.preventDefault();
			dialogEl.focus();
			return;
		}
		const first = items[0];
		const last = items[items.length - 1];
		const active = document.activeElement;
		if (event.shiftKey && (active === first || active === dialogEl)) {
			event.preventDefault();
			last.focus();
		} else if (!event.shiftKey && active === last) {
			event.preventDefault();
			first.focus();
		} else if (!dialogEl.contains(active)) {
			event.preventDefault();
			first.focus();
		}
	}

	function onKeydown(event: KeyboardEvent) {
		if (!target) return;
		// A modal opened from inside the drawer handles its own keys.
		if (document.querySelector('dialog[open]')) return;
		if (event.key === 'Escape') {
			event.preventDefault();
			closeLocationDrawer();
		} else if (event.key === 'Tab') {
			trapTab(event);
		}
	}

	function interceptLocationLink(event: MouseEvent) {
		if (event.defaultPrevented || event.button !== 0) return;
		if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

		const eventTarget = event.target;
		if (!(eventTarget instanceof Element)) return;

		const anchor = eventTarget.closest('a');
		if (!anchor) return;
		if (anchor.target === '_blank' || anchor.hasAttribute('download')) return;
		if (anchor.dataset.locationDrawer === 'ignore') return;

		const href = anchor.getAttribute('href');
		if (!href || href.startsWith('mailto:') || href.startsWith('tel:')) return;
		if (!openLocationHref(anchor.href)) return;

		event.preventDefault();
		event.stopPropagation();
	}
</script>

<svelte:window onkeydowncapture={onKeydown} onclickcapture={interceptLocationLink} />

{#if target && shown}
	<div class="fixed inset-0 z-[1100]">
		<button
			type="button"
			class="absolute inset-0 bg-black/40 backdrop-blur-[2px]"
			aria-label={$t('about.close')}
			onclick={closeLocationDrawer}
			transition:fade={{ duration: prefersReducedMotion.current ? 0 : 150 }}
		></button>

		<div
			class={[
				'absolute inset-x-0 top-10 bottom-0 overflow-hidden rounded-t-3xl bg-base-100 shadow-2xl focus:outline-none md:inset-y-3 md:end-3 md:start-auto md:w-[min(40rem,92vw)] md:rounded-3xl md:border md:border-base-300',
				pull.pulled === 0 && 'transition-[translate] duration-200 motion-reduce:transition-none'
			]}
			style:translate={pull.pulled ? `0 ${pull.pulled}px` : undefined}
			role="dialog"
			aria-modal="true"
			tabindex="-1"
			bind:this={dialogEl}
			aria-label={$t('map.view_details')}
			transition:fly={slide()}
		>
			<div
				class="location-drawer relative h-full w-full overflow-y-auto overscroll-contain bg-base-100"
			>
				<div
					class="sticky top-0 z-30 flex items-center justify-between gap-2 bg-base-100/90 px-3 pt-4 pb-2 backdrop-blur max-md:touch-none md:pt-2"
					role="presentation"
					{...pull.handlers}
				>
					<span
						class="absolute top-2 left-1/2 h-1.5 w-12 -translate-x-1/2 rounded-full bg-base-content/25 md:hidden"
						aria-hidden="true"
					></span>
					<button
						type="button"
						class="btn btn-circle btn-sm"
						aria-label={$t('about.close')}
						onclick={closeLocationDrawer}
					>
						<Close class="h-5 w-5" />
					</button>
					<a
						class="btn btn-sm gap-1.5 rounded-full"
						href="/locations/{shown.id}{shown.hash}"
						data-location-drawer="ignore"
					>
						<OpenInNew class="h-4 w-4" />
						{$t('adventures.open_full_page')}
					</a>
				</div>

				{#key shown}
					{#await loadLocation(shown.id, shown.hash)}
						<div class="flex min-h-[50vh] items-center justify-center">
							<span class="loading loading-spinner h-16 w-16 text-primary"></span>
						</div>
					{:then [result, pageModule]}
						{#if result.type === 'loaded'}
							{@const LocationPage = pageModule.default}
							<LocationPage data={result.data} embedded scrollHash={shown.hash} />
						{:else}
							<div class="p-8 text-center">
								<p class="text-lg">{$t('adventures.location_not_found')}</p>
							</div>
						{/if}
					{:catch}
						<div class="p-8 text-center">
							<p class="text-lg">{$t('adventures.location_not_found')}</p>
						</div>
					{/await}
				{/key}
			</div>
		</div>
	</div>
{/if}

<style>
	.location-drawer {
		transform: translateZ(0);
	}

	.location-drawer :global(.hero) {
		min-height: 12rem;
	}

	.location-drawer :global(h1) {
		font-size: 1.5rem;
		line-height: 1.2;
	}

	.location-drawer :global(.min-h-screen) {
		min-height: 24rem;
	}
</style>
