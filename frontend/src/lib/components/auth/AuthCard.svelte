<!-- The card of every page around an account: log in, sign up, reset, verify. -->
<script lang="ts">
	import type { Component, Snippet } from 'svelte';
	import { untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import ImageInfoModal from '#lib/components/ImageInfoModal.svelte';
	import type { Background } from '#lib/types.js';
	import AlertCircle from '~icons/mdi/alert-circle-outline';
	import FileImageBox from '~icons/mdi/file-image-box';
	import Information from '~icons/mdi/information-outline';
	import CheckCircle from '~icons/mdi/check-circle-outline';

	interface Props {
		title: string;
		text?: string;
		icon: Component<{ class?: string }>;
		tone?: 'primary' | 'warning' | 'success';
		scene: { quote: { quote: string; author: string }; background: Background };
		/** Said above the first field. */
		notice?: { tone: 'error' | 'info' | 'success'; text: string } | null;
		/** The form, or the button that leads on. */
		children?: Snippet;
		/** Links to the other account pages. */
		links?: Snippet;
	}

	let {
		title,
		text,
		icon: Icon,
		tone = 'primary',
		scene,
		notice = null,
		children,
		links
	}: Props = $props();

	// Kept as first shown: a refused form loads the page's data again, with another photo and quote.
	const { quote, background } = untrack(() => scene);
	// Some of these pages are deeper than one level, and the addresses are relative.
	const photo = background?.url ? { ...background, url: `/${background.url}` } : null;
	let showPhoto = $state(false);

	const tones = {
		primary: 'bg-primary/10 text-primary',
		warning: 'bg-warning/15 text-warning',
		success: 'bg-success/15 text-success'
	};
	const notices = {
		error: { look: 'alert-error', icon: AlertCircle },
		info: { look: 'alert-info', icon: Information },
		success: { look: 'alert-success', icon: CheckCircle }
	};

	// The form can be longer than the screen, with its button at the end.
	function reveal(node: HTMLElement) {
		node.scrollIntoView({ block: 'nearest' });
	}
</script>

<svelte:head>
	<title>{title} · AdventureLog</title>
</svelte:head>

{#if showPhoto && photo}
	<ImageInfoModal background={photo} on:close={() => (showPhoto = false)} />
{/if}

<div class="relative min-h-[calc(100dvh-var(--navbar-height))] bg-base-200">
	{#if photo}
		<div
			class="fixed inset-0 bg-cover bg-center bg-no-repeat"
			style="background-image: url('{photo.url}')"
		></div>
	{/if}

	<div class="relative z-10 mx-auto w-full max-w-5xl px-4 pt-6 pb-10 sm:pt-12 lg:pt-16 lg:pb-16">
		<div
			class="mx-auto grid max-w-lg overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-2xl lg:max-w-none lg:grid-cols-2"
		>
			<div class="mx-auto w-full max-w-md px-5 py-7 sm:px-8 sm:py-10 lg:py-14">
				<div class="flex items-center gap-3">
					<div class="shrink-0 rounded-xl p-2.5 {tones[tone]}"><Icon class="h-6 w-6" /></div>
					<h1 class="text-2xl font-bold wrap-anywhere">{title}</h1>
				</div>
				{#if text}<p class="mt-3 text-base-content/70">{text}</p>{/if}

				{#if notice}
					{@const look = notices[notice.tone]}
					{#key notice}
						<div
							class="mt-5 alert scroll-mt-24 rounded-xl alert-soft {look.look}"
							role={notice.tone === 'error' ? 'alert' : 'status'}
							{@attach reveal}
						>
							<look.icon class="h-5 w-5 shrink-0" />
							<span>{notice.text}</span>
						</div>
					{/key}
				{/if}

				{#if children}<div class="mt-6">{@render children()}</div>{/if}

				{#if links}
					<div
						class="mt-7 flex flex-wrap justify-between gap-x-6 gap-y-2 border-t border-base-300 pt-4 text-sm"
					>
						{@render links()}
					</div>
				{/if}
			</div>

			<div
				class="hidden items-center justify-center border-l border-base-300 bg-linear-to-b from-primary/5 to-primary/20 p-12 lg:flex"
			>
				{#if quote?.quote}
					<figure class="max-w-sm">
						<blockquote class="text-xl leading-relaxed font-medium text-balance">
							“{quote.quote}”
						</blockquote>
						<figcaption class="mt-4 text-base-content/70">{quote.author}</figcaption>
					</figure>
				{/if}
			</div>
		</div>
	</div>

	{#if photo}
		<button
			type="button"
			class="btn fixed right-4 bottom-4 z-20 btn-circle border-base-300 bg-base-100/80 btn-sm max-lg:hidden"
			aria-label={$t('settings.about_this_background')}
			title={$t('settings.about_this_background')}
			onclick={() => (showPhoto = true)}
		>
			<FileImageBox class="h-4 w-4" />
		</button>
	{/if}
</div>
