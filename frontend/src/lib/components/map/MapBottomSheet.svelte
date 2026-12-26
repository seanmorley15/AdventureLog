<script lang="ts">
	import type { Snippet } from 'svelte';
	import { fly } from 'svelte/transition';
	import { prefersReducedMotion } from 'svelte/motion';
	import { t } from 'svelte-i18n';
	import { PullToClose } from '#lib/utils/pullToClose.svelte.js';
	import Close from '~icons/mdi/close';

	interface Props {
		label: string;
		onclose: () => void;
		children: Snippet;
	}

	let { label, onclose, children }: Props = $props();

	const pull = new PullToClose(() => {
		pull.pulled = 0;
		onclose();
	});
</script>

<!-- Below the map on a phone, beside it on a low screen. Its height is fixed, so what the map shows
     above it stays put while the details load. -->
<div
	class={[
		'absolute inset-x-0 bottom-0 z-30 flex h-[45%] flex-col overflow-hidden rounded-t-3xl border-t border-base-300 bg-base-100 shadow-2xl lg:hidden short:right-auto short:h-full short:w-80 short:rounded-none short:border-t-0 short:border-r',
		pull.pulled === 0 && 'transition-[translate] duration-200 motion-reduce:transition-none'
	]}
	style:translate={pull.pulled ? `0 ${pull.pulled}px` : undefined}
	role="region"
	aria-label={label}
	transition:fly={{ y: '100%', opacity: 1, duration: prefersReducedMotion.current ? 0 : 240 }}
>
	<div
		class="flex h-6 shrink-0 cursor-grab touch-none items-center justify-center active:cursor-grabbing short:h-3 short:cursor-auto"
		role="presentation"
		{...pull.handlers}
	>
		<span class="h-1.5 w-12 rounded-full bg-base-content/25 short:hidden" aria-hidden="true"></span>
	</div>
	<button
		type="button"
		class="btn btn-circle btn-ghost btn-sm absolute top-3 right-3 z-10 bg-base-200"
		aria-label={$t('about.close')}
		onclick={onclose}
	>
		<Close class="h-5 w-5" />
	</button>
	<div class="flex min-h-0 flex-1 flex-col">{@render children()}</div>
</div>
