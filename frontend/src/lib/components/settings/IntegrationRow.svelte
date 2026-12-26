<!-- One outside service: a row, and its form once "Connect" or "Edit" is pressed. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { t } from 'svelte-i18n';

	interface Props {
		name: string;
		logo: string;
		description: string;
		/** The page of the documentation about it. */
		docs: string;
		on: boolean;
		/** What on and off are called, when not "Connected" and "Not connected". */
		onLabel?: string;
		offLabel?: string;
		/** The server it is connected to, or what to do next. */
		detail?: string;
		/** Buttons: Connect, or Edit, Test and Disconnect. */
		actions?: Snippet;
		/** The form, while it is open. */
		children?: Snippet;
	}

	let {
		name,
		logo,
		description,
		docs,
		on,
		onLabel = $t('settings.connected'),
		offLabel = $t('settings.not_connected'),
		detail,
		actions,
		children
	}: Props = $props();
</script>

<li class="py-4 first:pt-0 last:pb-0">
	<div class="flex flex-wrap items-start gap-x-4 gap-y-3">
		<img
			src={logo}
			alt=""
			class="h-10 w-10 shrink-0 rounded-lg border border-base-300 bg-base-100 object-contain p-1.5"
		/>
		<div class="min-w-0 flex-1 basis-48">
			<div class="flex flex-wrap items-center gap-x-3 gap-y-1">
				<h3 class="font-semibold">{name}</h3>
				<span class="badge badge-sm {on ? 'badge-success' : 'badge-ghost'}">
					{on ? onLabel : offLabel}
				</span>
			</div>
			<p class="text-sm text-base-content/70">
				{description}
				<a
					class="link whitespace-nowrap link-primary"
					href={docs}
					target="_blank"
					rel="noopener noreferrer">{$t('settings.integrations_hub.learn_more')}</a
				>
			</p>
			{#if detail}<p class="mt-1 text-sm break-all">{detail}</p>{/if}
		</div>
		{#if actions}<div class="flex flex-wrap gap-2 max-sm:w-full max-sm:pl-14">
				{@render actions()}
			</div>{/if}
	</div>
	{#if children}
		<div class="mt-4 max-w-xl space-y-4 rounded-xl bg-base-200 p-4">{@render children()}</div>
	{/if}
</li>
