<script lang="ts">
	import { t } from 'svelte-i18n';
	import SettingsCard from './SettingsCard.svelte';
	import OpenInNew from '~icons/mdi/open-in-new';
	import ShieldAccount from '~icons/mdi/shield-account';

	let { publicUrl }: { publicUrl: string } = $props();
</script>

<SettingsCard
	icon={ShieldAccount}
	title={$t('navbar.admin_panel')}
	description={$t('settings.section_admin_hint')}
>
	<a class="btn btn-primary" href={`${publicUrl}/admin/`} target="_blank" rel="noreferrer">
		{$t('settings.open_admin_panel')}
		<OpenInNew class="h-4 w-4" />
	</a>
</SettingsCard>
