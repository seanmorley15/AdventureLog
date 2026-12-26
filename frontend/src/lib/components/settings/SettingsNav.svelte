<!-- The sections: a column beside the open one, or the whole page on phones and tablets. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { settingsSections } from '#lib/settings-sections.js';
	import ChevronRight from '~icons/mdi/chevron-right';
	import Information from '~icons/mdi/information-outline';

	interface Props {
		activeSection: string;
		isStaff?: boolean;
		onAbout: () => void;
	}

	let { activeSection, isStaff = false, onAbout }: Props = $props();

	const rowClass =
		'flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary lg:py-2.5';
	const tileClass = 'shrink-0 rounded-xl bg-primary/10 p-2 text-primary lg:bg-transparent lg:p-0';
</script>

<div
	class="rounded-box border border-base-300 bg-base-100 p-2 shadow-sm lg:sticky lg:top-[calc(var(--navbar-height)+6.5rem)] lg:p-3"
>
	<nav aria-label={$t('settings.settings_page')} class="flex flex-col gap-1">
		{#each settingsSections(isStaff) as section (section.id)}
			{@const active = activeSection === section.id}
			<a
				href="/settings?tab={section.id}"
				aria-current={active ? 'page' : undefined}
				class={[rowClass, 'hover:bg-base-200', active && 'lg:bg-primary/10 lg:text-primary']}
			>
				<span class={tileClass}><section.icon class="h-5 w-5" /></span>
				<span class="min-w-0 flex-1">
					<span class="block font-semibold">{$t(section.label)}</span>
					<span class="block text-sm text-base-content/70 lg:hidden">{$t(section.hint)}</span>
				</span>
				<ChevronRight class="h-5 w-5 shrink-0 text-base-content/50 lg:hidden rtl:rotate-180" />
			</a>
		{/each}
		<div class="mx-3 my-1 border-t border-base-300"></div>
		<button type="button" class="{rowClass} hover:bg-base-200" onclick={onAbout}>
			<span class={tileClass}><Information class="h-5 w-5" /></span>
			<span class="font-semibold">{$t('settings.about_app')}</span>
		</button>
	</nav>
</div>
