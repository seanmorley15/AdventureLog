<script lang="ts">
	import { t } from 'svelte-i18n';

	import Tabs from '#lib/components/shared/Tabs.svelte';

	interface Props {
		activeSection: string;
		isStaff?: boolean;
		onSelect: (sectionId: string) => void;
	}

	let { activeSection, isStaff = false, onSelect }: Props = $props();

	type NavItem = { id: string; icon: string; label: () => string };

	let navItems = $derived([
		{ id: 'profile', icon: '👤', label: () => $t('navbar.profile') },
		{ id: 'emails', icon: '📧', label: () => $t('settings.emails') },
		{ id: 'security', icon: '🔒', label: () => $t('settings.security') },
		{ id: 'integrations', icon: '🔗', label: () => $t('settings.integrations') },
		{ id: 'data', icon: '📦', label: () => $t('settings.data_and_storage') },
		{ id: 'danger', icon: '⚠️', label: () => $t('settings.danger_zone') },
		...(isStaff ? [{ id: 'admin', icon: '⚙️', label: () => $t('settings.administration') }] : []),
		{ id: 'about', icon: 'ℹ️', label: () => $t('settings.about') }
	] satisfies NavItem[]);
</script>

<!-- One row on phones and tablets, so the settings themselves start near the top. -->
<div class="lg:hidden">
	<Tabs
		label={$t('settings.settings_page')}
		tabs={navItems.map((item) => ({ id: item.id, label: `${item.icon} ${item.label()}` }))}
		value={activeSection}
		onChange={onSelect}
	/>
</div>
<div
	class="sticky top-[calc(var(--navbar-height)+7rem)] rounded-box border border-base-300 bg-base-100 p-3 shadow-sm max-lg:hidden"
>
	<nav class="flex flex-col gap-1">
		{#each navItems as item (item.id)}
			<button
				type="button"
				class={[
					'flex items-center gap-3 w-full rounded-xl px-3 py-2.5 text-left font-semibold transition-colors',
					activeSection === item.id
						? item.id === 'danger'
							? 'bg-error text-error-content'
							: 'bg-primary text-primary-content'
						: 'text-base-content hover:bg-base-200'
				]}
				onclick={() => onSelect(item.id)}
			>
				<span class="w-6 text-center text-lg">{item.icon}</span>
				<span>{item.label()}</span>
			</button>
		{/each}
	</nav>
</div>
