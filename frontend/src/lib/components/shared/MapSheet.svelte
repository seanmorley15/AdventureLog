<script lang="ts">
	import { untrack, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import MapIcon from '~icons/mdi/map-outline';
	import ListIcon from '~icons/mdi/format-list-bulleted';

	interface Props {
		mapPane: Snippet;
		children: Snippet;
		/** On a phone the sheet opens over the whole map. */
		startFull?: boolean;
		/** On a phone show the content or the map, each on the whole screen, with a button between them. */
		switchable?: boolean;
		/** Which of the two a `switchable` one shows. */
		showMap?: boolean;
		/** What scrolls the content. On low screens the page does, and this never moves. */
		scroller?: HTMLElement | null;
	}

	let {
		mapPane,
		children,
		startFull = false,
		switchable = false,
		showMap = $bindable(false),
		scroller = $bindable(null)
	}: Props = $props();

	/** The share of the height left to the map while the sheet is down. */
	const MAP_SHARE = 0.25;

	let root: HTMLElement | null = $state(null);
	let full = $state(untrack(() => startFull || switchable));
	/** Where the sheet's top edge is while a finger holds it, in pixels. */
	let dragTop = $state<number | null>(null);
	let grabbedAt = 0;
	let dragged = false;

	const mapHeight = () => (root?.clientHeight ?? 0) * MAP_SHARE;

	function grab(event: PointerEvent) {
		(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
		grabbedAt = event.clientY - (full ? 0 : mapHeight());
		dragged = false;
		dragTop = full ? 0 : mapHeight();
	}

	function drag(event: PointerEvent) {
		if (dragTop == null) return;
		const top = Math.min(mapHeight(), Math.max(0, event.clientY - grabbedAt));
		if (Math.abs(top - (full ? 0 : mapHeight())) > 4) dragged = true;
		dragTop = top;
	}

	function release() {
		if (dragged && dragTop != null) full = dragTop < mapHeight() / 2;
		dragTop = null;
	}

	function toggle() {
		// The click that ends a drag has nothing left to do.
		if (!dragged) full = !full;
		dragged = false;
	}
</script>

<!-- Side by side on wide screens. On a phone the content is a sheet over the map, and on low
     screens it follows the map and the page scrolls. -->
<div
	bind:this={root}
	class="group/sheet relative h-full min-h-0 lg:grid lg:grid-cols-2 lg:gap-4 short:h-auto short:space-y-3"
>
	<div
		class={[
			'overflow-hidden rounded-box transition-[visibility] duration-200 lg:col-start-2 lg:row-start-1 lg:h-full lg:min-h-0 short:h-48',
			// The sheet covers the last 1rem of the map: the credits stay above it.
			switchable
				? 'h-full'
				: 'h-[calc(25%+1rem)] max-lg:[&_.maplibregl-ctrl-bottom-right]:bottom-4 short:[&_.maplibregl-ctrl-bottom-right]:bottom-0',
			(switchable ? !showMap : full && dragTop == null) && 'max-lg:invisible short:visible'
		]}
	>
		{@render mapPane()}
	</div>

	<div
		class={[
			'absolute inset-x-0 bottom-0 z-10 flex flex-col overflow-hidden rounded-t-3xl bg-base-100 shadow-2xl lg:static lg:z-auto lg:col-start-1 lg:row-start-1 lg:h-full lg:min-h-0 lg:rounded-none lg:bg-transparent lg:shadow-none short:static short:overflow-visible short:rounded-none short:shadow-none',
			dragTop == null && 'transition-[top] duration-200 motion-reduce:transition-none',
			switchable && 'max-lg:rounded-none max-lg:shadow-none',
			switchable && showMap && 'max-lg:invisible short:visible'
		]}
		style:top={dragTop == null ? (full ? '0' : `${MAP_SHARE * 100}%`) : `${dragTop}px`}
	>
		{#if !switchable}<button
				type="button"
				class="flex h-6 w-full shrink-0 cursor-grab touch-none items-center justify-center active:cursor-grabbing lg:hidden short:hidden"
				aria-label={full ? $t('story.show_map') : $t('story.hide_map')}
				onpointerdown={grab}
				onpointermove={drag}
				onpointerup={release}
				onpointercancel={release}
				onclick={toggle}
			>
				<span class="h-1.5 w-12 rounded-full bg-base-content/25"></span>
			</button>{/if}
		<div
			bind:this={scroller}
			class="planner-pane min-h-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain px-2 pb-8 [scrollbar-width:none] lg:px-0 lg:pb-2 short:overflow-visible short:px-0"
		>
			{@render children()}
		</div>
	</div>

	{#if switchable}
		<button
			type="button"
			class="btn btn-primary absolute bottom-5 left-1/2 z-20 -translate-x-1/2 gap-2 rounded-full shadow-lg group-has-data-selection-bar/sheet:hidden lg:hidden short:hidden"
			onclick={() => (showMap = !showMap)}
		>
			{#if showMap}
				<ListIcon class="h-5 w-5" />{$t('map.list')}
			{:else}
				<MapIcon class="h-5 w-5" />{$t('navbar.map')}
			{/if}
		</button>
	{/if}
</div>
