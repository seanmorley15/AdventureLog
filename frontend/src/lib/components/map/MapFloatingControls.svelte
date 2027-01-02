<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { fade } from 'svelte/transition';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import { safeMapResize } from '#lib/map/renderGuard.js';
	import MapStyleSelector from '#lib/components/map/MapStyleSelector.svelte';
	import PlusIcon from '~icons/mdi/plus';
	import MinusIcon from '~icons/mdi/minus';
	import CrosshairsGpsIcon from '~icons/mdi/crosshairs-gps';
	import FullscreenIcon from '~icons/mdi/fullscreen';
	import FullscreenExitIcon from '~icons/mdi/fullscreen-exit';

	interface Props {
		map?: any;
		basemapType?: string;
		showBasemapSelector?: boolean;
		fullscreenTarget?: HTMLElement | null;
		/** When true, render inline (no absolute positioning) for use inside a parent toolbar. */
		embedded?: boolean;
	}

	let {
		map = undefined,
		basemapType = $bindable('default'),
		showBasemapSelector = true,
		fullscreenTarget = null,
		embedded = false
	}: Props = $props();

	let isFullscreen = $state(false);
	let locating = $state(false);

	// Turned or tilted by a right-click drag or two fingers: only then is there something to reset.
	let bearing = $state(0);
	let pitch = $state(0);
	const turned = $derived(Math.abs(bearing) > 0.5 || pitch > 0.5);
	$effect(() => {
		if (!map) return;
		const read = () => {
			bearing = map.getBearing();
			pitch = map.getPitch();
		};
		read();
		map.on('rotate', read);
		map.on('pitch', read);
		return () => {
			map.off('rotate', read);
			map.off('pitch', read);
		};
	});

	const btnClass =
		'btn btn-sm btn-square min-h-8 h-8 w-8 max-sm:h-11 max-sm:min-h-11 max-sm:w-11 bg-transparent hover:bg-base-200/80 border-0 rounded-none shadow-none';

	function getFullscreenElement(): HTMLElement | null {
		if (fullscreenTarget) return fullscreenTarget;
		const container = map?.getContainer?.();
		if (!container) return null;
		return (
			container.closest('.fullmap-root') ??
			container.closest('.relative') ??
			container.parentElement ??
			container
		);
	}

	function zoomIn() {
		map?.zoomIn?.({ duration: 250 });
	}

	function zoomOut() {
		map?.zoomOut?.({ duration: 250 });
	}

	function resetNorth() {
		map?.resetNorthPitch?.({ duration: 400 });
		// The button goes away; keyboard users carry on from the map.
		map?.getCanvas?.().focus({ preventScroll: true });
	}

	function locateUser() {
		if (!map) return;
		if (!navigator.geolocation) {
			addToast('warning', $t('map.geolocation_unavailable'));
			return;
		}

		locating = true;
		navigator.geolocation.getCurrentPosition(
			(position) => {
				map.flyTo({
					center: [position.coords.longitude, position.coords.latitude],
					zoom: Math.max(map.getZoom(), 14),
					duration: 800
				});
				locating = false;
			},
			() => {
				addToast('warning', $t('map.geolocation_denied'));
				locating = false;
			},
			{ enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
		);
	}

	async function toggleFullscreen() {
		const target = getFullscreenElement();
		if (!target) return;

		try {
			if (!document.fullscreenElement) {
				await target.requestFullscreen();
			} else {
				await document.exitFullscreen();
			}
		} catch {
			addToast('warning', $t('map.fullscreen_failed'));
		}
	}

	function handleFullscreenChange() {
		isFullscreen = Boolean(document.fullscreenElement);
		requestAnimationFrame(() => {
			safeMapResize(map);
		});
	}

	onMount(() => {
		document.addEventListener('fullscreenchange', handleFullscreenChange);
	});

	onDestroy(() => {
		document.removeEventListener('fullscreenchange', handleFullscreenChange);
	});
</script>

<div
	class:absolute={!embedded}
	class:top-3={!embedded}
	class:end-3={!embedded}
	class:z-20={!embedded}
	class:pointer-events-none={!embedded}
	class:relative={embedded}
	class="flex items-center"
	role="toolbar"
	aria-label={$t('map.map_controls')}
>
	<div
		class="pointer-events-auto flex items-center rounded-xl border border-base-300 shadow-md bg-base-100/90 backdrop-blur-lg divide-x divide-base-300/80 overflow-visible"
	>
		{#if showBasemapSelector}
			<div class="shrink-0 relative z-[60]">
				<MapStyleSelector bind:basemapType />
			</div>
		{/if}

		<!-- Not on phones, where two fingers do it and every control covers map. -->
		<button
			type="button"
			class="{btnClass} max-sm:hidden"
			onclick={zoomIn}
			aria-label={$t('map.zoom_in')}
		>
			<PlusIcon class="w-5 h-5" />
		</button>
		<button
			type="button"
			class="{btnClass} max-sm:hidden"
			onclick={zoomOut}
			aria-label={$t('map.zoom_out')}
		>
			<MinusIcon class="w-5 h-5" />
		</button>
		<button
			type="button"
			class={btnClass}
			disabled={locating}
			onclick={locateUser}
			aria-label={$t('map.locate_me')}
		>
			{#if locating}
				<span class="loading loading-spinner loading-sm"></span>
			{:else}
				<CrosshairsGpsIcon class="w-5 h-5" />
			{/if}
		</button>
		<button
			type="button"
			class={btnClass}
			onclick={toggleFullscreen}
			aria-label={isFullscreen ? $t('map.exit_fullscreen') : $t('map.enter_fullscreen')}
		>
			{#if isFullscreen}
				<FullscreenExitIcon class="w-5 h-5" />
			{:else}
				<FullscreenIcon class="w-5 h-5" />
			{/if}
		</button>
	</div>

	{#if turned}
		<!-- Below the bar, so the other buttons stay put and a phone's search box keeps its width. -->
		<button
			type="button"
			class="pointer-events-auto absolute end-0 top-full mt-2 grid h-9 w-9 cursor-pointer place-items-center rounded-full border border-base-300 bg-base-100/90 shadow-md backdrop-blur-lg hover:bg-base-200 max-sm:h-11 max-sm:w-11"
			transition:fade={{ duration: 150 }}
			onclick={resetNorth}
			aria-label={$t('map.reset_north')}
		>
			<svg
				viewBox="0 0 24 24"
				class="h-6 w-6"
				style:transform="rotate({-bearing}deg)"
				aria-hidden="true"
			>
				<path d="M12 2 16 12H8Z" class="fill-error" />
				<path d="M12 22 8 12h8Z" class="fill-base-content/40" />
			</svg>
		</button>
	{/if}
</div>
