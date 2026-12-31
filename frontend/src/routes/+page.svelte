<script lang="ts">
	import { preloadData } from '$app/navigation';
	import { t } from 'svelte-i18n';
	import { onMount } from 'svelte';
	import type { Background } from '#lib/types.js';
	import MapMarker from '~icons/mdi/map-marker';

	let { data } = $props();

	let background: Background = $derived(data.props?.background ?? { url: '' });

	onMount(() => {
		// Warm up the login and signup loads so the transition starts instantly
		const idle = window.requestIdleCallback ?? ((cb: () => void) => setTimeout(cb, 600));
		idle(() => {
			preloadData('/login').catch(() => {});
			preloadData('/signup').catch(() => {});
		});
	});
</script>

<svelte:head>
	<title>AdventureLog</title>
	<meta
		name="description"
		content="AdventureLog is a platform to log your adventures and plan your travel."
	/>
</svelte:head>

<div class="min-h-[calc(100dvh-var(--navbar-height))] bg-base-100 flex">
	<div
		class="mx-auto flex w-full max-w-7xl flex-col gap-6 px-4 py-6 sm:px-6 lg:gap-8 lg:px-10 lg:py-10"
	>
		<div
			class="flex flex-col gap-6 max-lg:order-last max-lg:px-2 lg:flex-row lg:items-end lg:justify-between"
		>
			<div>
				<h1 class="text-4xl font-bold tracking-tight text-balance text-primary sm:text-6xl">
					{$t('home.where_next_1')}
					{$t('home.where_next_2')}
				</h1>
				<p class="mt-3 text-lg text-balance text-base-content/80">{$t('home.welcome_line')}</p>
			</div>
			<div class="flex shrink-0 gap-3 max-sm:*:flex-1">
				<a href="/login" class="btn px-8 btn-lg btn-primary">{$t('auth.login')}</a>
				<a href="/signup" class="btn px-8 btn-outline btn-lg">{$t('auth.signup')}</a>
			</div>
		</div>

		<!-- A photo, and beside it where it was taken. -->
		<div
			class="flex flex-1 flex-col overflow-hidden rounded-box border border-base-300 shadow-xl sm:flex-row"
		>
			<div class="relative min-h-48 flex-1 bg-base-200">
				{#if background.url}
					<img src={background.url} alt="" class="absolute inset-0 size-full object-cover" />
				{/if}
			</div>
			{#if background.location}
				<div
					class="relative flex items-center gap-4 bg-linear-to-b from-primary/5 to-primary/20 p-4 sm:w-64 sm:flex-col sm:items-start sm:justify-end sm:p-6 lg:w-80 lg:p-8"
				>
					<div class="contours lines absolute inset-0" aria-hidden="true"></div>
					<div class="relative shrink-0 rounded-xl bg-primary p-2.5 text-primary-content sm:p-3">
						<MapMarker class="size-7" />
					</div>
					<p class="relative min-w-0">
						<span class="block text-lg leading-snug font-bold text-balance sm:text-2xl"
							>{background.location}</span
						>
						{#if background.author}
							<span class="mt-1 block text-base-content/70"
								>{$t('settings.photo_by')} {background.author}</span
							>
						{/if}
					</p>
				</div>
			{/if}
		</div>
	</div>
</div>

<style>
	/* The map lines are drawn for a wide header; this panel is tall. */
	.lines {
		mask-size:
			auto max(100%, 22rem),
			100% 100%;
		mask-image:
			url('../lib/assets/contours.svg'), linear-gradient(to top, transparent 5%, #000 55%);
	}
</style>
