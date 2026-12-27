<!-- The row under the title of the World Travel pages: which ones to show, and a search. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import Tabs, { type Tab } from '#lib/components/shared/Tabs.svelte';
	import Search from '~icons/mdi/magnify';

	interface Props {
		tabs: Tab[];
		tab: string;
		query: string;
		placeholder: string;
	}

	let { tabs, tab = $bindable(), query = $bindable(), placeholder }: Props = $props();
</script>

<div class="flex flex-wrap items-center gap-2 sm:gap-3">
	<Tabs label={$t('adventures.status_filter')} {tabs} value={tab} onChange={(id) => (tab = id)} />
	<label class="input w-full bg-base-100 sm:w-72">
		<Search class="h-5 w-5 shrink-0 text-base-content/60" />
		<input type="search" {placeholder} aria-label={placeholder} bind:value={query} />
	</label>
</div>
