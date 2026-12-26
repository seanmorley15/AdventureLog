<!-- A form of the account pages: its button shows that it is busy, and cannot be sent twice. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { enhance } from '$app/forms';

	interface Props {
		action?: string;
		/** What the button says. */
		submit: string;
		children: Snippet;
	}

	let { action, submit, children }: Props = $props();

	let busy = $state(false);
</script>

<form
	method="post"
	{action}
	class="space-y-4"
	use:enhance={() => {
		busy = true;
		return async ({ update }) => {
			await update();
			busy = false;
		};
	}}
>
	{@render children()}
	<button type="submit" class="btn mt-2 w-full btn-primary" disabled={busy}>
		{#if busy}<span class="loading loading-sm loading-spinner"></span>{/if}
		{submit}
	</button>
</form>
