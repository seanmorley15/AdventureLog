<script lang="ts">
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import type { Schemas } from '#lib/api/index.js';

	interface Props {
		integration: 'immich' | 'wanderer' | 'strava' | 'endurain';
	}

	let { integration }: Props = $props();
	let testing = $state(false);

	async function test() {
		testing = true;
		try {
			const res = await fetch(`/api/integrations/${integration}/test/`, { method: 'POST' });
			const data = (await res.json()) as Schemas['IntegrationTestResult'];
			if (data.ok) addToast('success', $t('settings.integrations_hub.test_ok'));
			else addToast('error', data.message || $t('settings.integrations_hub.test_failed'));
		} catch {
			addToast('error', $t('settings.integrations_hub.test_failed'));
		} finally {
			testing = false;
		}
	}
</script>

<button type="button" class="btn btn-sm btn-outline" disabled={testing} onclick={test}>
	{#if testing}<span class="loading loading-spinner loading-xs"></span>{/if}
	{$t('settings.integrations_hub.test_connection')}
</button>
