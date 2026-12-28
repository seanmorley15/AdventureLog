<script lang="ts" module>
	import { register } from 'svelte-i18n';

	// Register the translations once per module, not once per render: on the server the
	// instance script runs for every request, and each register() call with a new loader
	// function is added to svelte-i18n's global queue, keeping that request alive.
	register('en', () => import('../locales/en.json'));
	register('es', () => import('../locales/es.json'));
	register('fr', () => import('../locales/fr.json'));
	register('de', () => import('../locales/de.json'));
	register('it', () => import('../locales/it.json'));
	register('zh', () => import('../locales/zh.json'));
	register('nl', () => import('../locales/nl.json'));
	register('sv', () => import('../locales/sv.json'));
	register('pl', () => import('../locales/pl.json'));
	register('ko', () => import('../locales/ko.json'));
	register('no', () => import('../locales/no.json'));
	register('ru', () => import('../locales/ru.json'));
	register('ja', () => import('../locales/ja.json'));
	register('ar', () => import('../locales/ar.json'));
	register('pt-br', () => import('../locales/pt-br.json'));
	register('ro', () => import('../locales/ro.json'));
	register('sk', () => import('../locales/sk.json'));
	register('tr', () => import('../locales/tr.json'));
	register('uk', () => import('../locales/uk.json'));
	register('hu', () => import('../locales/hu.json'));
	register('ca', () => import('../locales/ca.json'));
	register('cs', () => import('../locales/cs.json'));
	register('pt', () => import('../locales/pt.json'));
	register('sq', () => import('../locales/sq.json'));
	register('ta', () => import('../locales/ta.json'));
	register('id', () => import('../locales/id.json'));
	register('gsw', () => import('../locales/gsw.json'));
	register('lb', () => import('../locales/lb.json'));
</script>

<script lang="ts">
	import { browser } from '$app/env';
	import { invalidateAll } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, untrack } from 'svelte';
	import { init, locale, t, waitLocale } from 'svelte-i18n';
	import { UmamiAnalyticsEnv } from '@lukulent/svelte-umami';
	import { rememberTimezone } from '#lib/device-timezone.js';
	import { localeFromCookie, supportedLocale, textDirection } from '#lib/i18n-locales.js';

	let { data, children } = $props();

	if (browser) {
		// A saved choice (the cookie) when the app has that language; otherwise the browser's
		// language when there is a translation for it, else English. An unknown value is ignored.
		const initialLocale =
			supportedLocale(untrack(() => data.locale)) ??
			localeFromCookie(document.cookie) ??
			supportedLocale(navigator.language.split('-')[0]) ??
			'en';
		// A key missing from the chosen language shows the English text, never another language
		// (or a raw key id): English is the only complete locale.
		init({
			fallbackLocale: 'en',
			initialLocale
		});
		const saved = localeFromCookie(document.cookie);
		if (saved) locale.set(saved);
	}

	onMount(() => {
		if (!page.url.pathname.startsWith('/embed/') && rememberTimezone()) invalidateAll();
	});

	// The main pages have the bottom bar on phones; the pages of one thing, and Settings, do not.
	const hasDock = $derived(
		/^\/(dashboard|locations|collections|map|calendar|search|users)$|^\/(worldtravel|profile)(\/|$)/.test(
			page.url.pathname
		)
	);

	$effect(() => {
		if (!$locale) return;
		document.documentElement.lang = $locale;
		document.documentElement.dir = textDirection($locale);
	});

	let main: HTMLElement | undefined = $state();

	function skipToContent(event: MouseEvent) {
		event.preventDefault();
		main?.focus();
	}

	import Navbar from '#lib/components/Navbar.svelte';
	import RidgeLoader from '#lib/components/shared/RidgeLoader.svelte';
	import PhoneDock from '#lib/components/shared/PhoneDock.svelte';
	import NavigationProgress from '#lib/components/NavigationProgress.svelte';
	import Toast from '#lib/components/Toast.svelte';
	import CommandPalette from '#lib/components/search/CommandPalette.svelte';
	import LocationDrawer from '#lib/components/locations/LocationDrawer.svelte';
	import '../app.css';

	// Create a promise that resolves when the locale is ready
	export const localeLoaded = browser ? waitLocale() : Promise.resolve();
</script>

{#await localeLoaded}
	{#if !page.url.pathname.startsWith('/embed/')}
		<!-- The frame of the navbar at once, and a ridge line when the language file takes a while. -->
		<div
			class="flex h-(--navbar-height) items-center border-b border-base-300 bg-base-100 px-4"
			aria-hidden="true"
		>
			<img src="/favicon.png" alt="" class="h-10 w-10" />
		</div>
		<div class="late flex justify-center py-24">
			<RidgeLoader />
		</div>
	{/if}
{:then}
	{#if page.url.pathname.startsWith('/embed/')}
		<!-- Shown inside other websites: just the page, none of the app around it. -->
		{@render children?.()}
	{:else}
		<a
			href="#main"
			class="btn btn-primary sr-only focus:not-sr-only focus:fixed focus:top-2 focus:start-2 focus:z-60"
			onclick={skipToContent}>{$t('navbar.skip_to_content')}</a
		>
		<NavigationProgress />
		<Navbar {data} />
		{#if data.user}
			<CommandPalette />
		{/if}
		<Toast />
		<LocationDrawer />
		<main id="main" tabindex="-1" bind:this={main} class="pb-(--dock-h) outline-none">
			{@render children?.()}
		</main>
		{#if hasDock && data.user}<PhoneDock
				user={data.user}
				pendingInviteCount={data.pendingInviteCount}
			/>{/if}
	{/if}
{/await}

<UmamiAnalyticsEnv />

<svelte:head>
	<title>AdventureLog</title>
	<meta
		name="description"
		content="Embark, explore, remember with AdventureLog. AdventureLog is the ultimate travel companion."
	/>
</svelte:head>

<style>
	/* No sideways scroll. `clip` on the body, not `hidden`: a hidden body would become the box that
	   sticky headers stick to, and it never scrolls. */
	:global(html) {
		overflow-x: hidden;
		overflow-y: auto;
		/* Jumping to something on the page stops below the navbar. */
		scroll-padding-top: calc(var(--navbar-height) + 1rem);
	}

	:global(body) {
		overflow-x: clip;
	}

	.late {
		animation: late 1ms 300ms both;
	}
	@keyframes late {
		from {
			visibility: hidden;
		}
	}
</style>
