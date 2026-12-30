<!-- A small map in the current text color. Shows its children when there is none. -->
<script lang="ts">
	import { onDestroy, type Snippet } from 'svelte';

	interface Props {
		/** Its address (`mapPictureUrl`). Put the component in a `{#key}` block when it can change. */
		src: string;
		children: Snippet;
	}

	let { src, children }: Props = $props();

	// A map nobody looked at before is drawn first, which takes the server a few seconds, or longer
	// when a whole page of them is waiting.
	const RETRY_MS = 6000;
	const MOST_TRIES = 5;

	let tries = $state(1);
	let status: 'loading' | 'loaded' | 'missing' = $state('loading');
	let timer: ReturnType<typeof setTimeout> | undefined;
	const address = $derived(tries > 1 ? `${src}&try=${tries}` : src);

	function onMissing() {
		status = 'missing';
		if (tries < MOST_TRIES) timer = setTimeout(() => (tries += 1), RETRY_MS);
	}

	onDestroy(() => clearTimeout(timer));
</script>

<!-- Loads the map once it is near the screen, and says when it is there. A mask is asked for as
     `crossorigin`: asked for in the same way here, it is loaded once and not twice. -->
<img
	src={address}
	alt=""
	crossorigin="anonymous"
	loading="lazy"
	class="absolute inset-0 h-full w-full opacity-0"
	onload={() => (status = 'loaded')}
	onerror={onMissing}
/>
{#if status === 'missing'}
	{@render children()}
{:else}
	<div class={['absolute inset-0 bg-current/20', status === 'loaded' && 'land']}></div>
	{#if status === 'loaded'}
		<div
			class="picture absolute inset-0 bg-current mask-cover"
			style:mask-image="url('{address}')"
		></div>
	{/if}
{/if}

<style>
	/* The browser paints a mask a moment after its picture has loaded. Until then the map is next to
	   invisible and its land stays, and then they change places at once, so that nothing blinks. */
	.picture {
		animation: hold 100ms step-end;
		--held: 0.01;
	}
	.land {
		opacity: 0;
		animation: hold 100ms step-end;
		--held: 1;
	}
	@keyframes hold {
		from {
			opacity: var(--held);
		}
	}
</style>
