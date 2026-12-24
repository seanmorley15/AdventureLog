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
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { init, locale, waitLocale } from 'svelte-i18n';
	import { UmamiAnalyticsEnv } from '@lukulent/svelte-umami';
	import { localeFromCookie, supportedLocale } from '#lib/i18n-locales.js';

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

	import Navbar from '#lib/components/Navbar.svelte';
	import Toast from '#lib/components/Toast.svelte';
	import CommandPalette from '#lib/components/search/CommandPalette.svelte';
	import LocationDrawer from '#lib/components/locations/LocationDrawer.svelte';
	import '../app.css';

	// Create a promise that resolves when the locale is ready
	export const localeLoaded = browser ? waitLocale() : Promise.resolve();
</script>

{#await localeLoaded}
	<!-- You can add a loading indicator here if needed -->
{:then}
	{#if page.url.pathname.startsWith('/embed/')}
		<!-- Shown inside other websites: just the page, none of the app around it. -->
		{@render children?.()}
	{:else}
		<Navbar {data} />
		{#if data.user}
			<CommandPalette />
		{/if}
		<Toast />
		<LocationDrawer />
		{@render children?.()}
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
	/* Prevent unwanted horizontal scroll and ensure single scrollbar */
	:global(html) {
		overflow-x: hidden;
		overflow-y: auto;
	}

	:global(body) {
		overflow: hidden;
	}

	/* Ensure slot content doesn't create nested scrollbars */
	:global(body > div) {
		overflow: visible;
	}
</style>
