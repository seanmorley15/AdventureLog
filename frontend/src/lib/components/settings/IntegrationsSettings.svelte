<script lang="ts">
	import { apiErrorMessage } from '#lib/api/index.js';
	import { t } from 'svelte-i18n';
	import { addToast } from '#lib/toasts.js';
	import type {
		EndurainIntegration,
		ImmichIntegration,
		User,
		WandererIntegration
	} from '#lib/types.js';
	import ImmichLogo from '#lib/assets/immich.svg';
	import GoogleMapsLogo from '#lib/assets/google_maps.svg';
	import StravaLogo from '#lib/assets/strava.svg';
	import WandererLogoSrc from '#lib/assets/wanderer.svg';
	import EndurainLogo from '#lib/assets/endurain.png';
	import TestConnectionButton from './TestConnectionButton.svelte';
	import IntegrationRow from './IntegrationRow.svelte';
	import SettingsCard from './SettingsCard.svelte';
	import { BUILTIN_INTEGRATIONS } from './integrationCatalog';
	import MapIcon from '~icons/mdi/map';
	import BookOpenPageVariant from '~icons/mdi/book-open-page-variant';
	import WeatherSunset from '~icons/mdi/weather-sunset';
	import MapSearch from '~icons/mdi/map-search';
	import LinkVariant from '~icons/mdi/link-variant';
	import ServerIcon from '~icons/mdi/server';
	import Sparkles from '~icons/mdi/sparkles';

	interface Props {
		user: User;
		immichIntegration?: ImmichIntegration | null;
		googleMapsEnabled?: boolean;
		stravaGlobalEnabled?: boolean;
		stravaUserEnabled?: boolean;
		wandererEnabled?: boolean;
		wandererIntegration?: WandererIntegration | null;
		endurainEnabled?: boolean;
		endurainIntegration?: EndurainIntegration | null;
	}

	let {
		user,
		immichIntegration = $bindable(null),
		googleMapsEnabled = $bindable(false),
		stravaGlobalEnabled = $bindable(false),
		stravaUserEnabled = $bindable(false),
		wandererEnabled = $bindable(false),
		wandererIntegration = $bindable(null),
		endurainEnabled = $bindable(false),
		endurainIntegration = $bindable(null)
	}: Props = $props();

	const DOCS = 'https://adventurelog.app/docs/configuration';
	const isLocal = (url: string) => url.includes('localhost') || url.includes('127.0.0.1');

	/** The one service whose form is open. */
	let editing = $state<'immich' | 'wanderer' | 'endurain' | null>(null);
	let saving = $state(false);

	function edit(service: 'immich' | 'wanderer' | 'endurain') {
		if (service === 'immich') {
			// The saved key is not shown.
			newImmichIntegration = immichIntegration
				? { ...immichIntegration, api_key: '' }
				: { server_url: '', api_key: '', id: '', copy_locally: true };
		} else if (service === 'wanderer') {
			newWandererIntegration = wandererIntegration
				? { ...wandererIntegration, api_key: '' }
				: { server_url: '', api_key: '', id: '' };
		} else resetEndurainForm();
		editing = service;
	}

	let endurainServerUrl = $state('');
	let endurainUsername = $state('');
	let endurainPassword = $state('');
	let endurainMfaCode = $state('');
	let endurainMfaRequired = $state(false);
	let endurainMfaUsername = '';
	let endurainMfaServerUrl = '';
	let endurainMfaToken = '';
	let endurainConnecting = $state(false);
	let endurainAuthStep = $state(false);

	let newImmichIntegration: ImmichIntegration = $state({
		server_url: '',
		api_key: '',
		id: '',
		copy_locally: true
	});

	let newWandererIntegration: WandererIntegration = $state({
		server_url: '',
		api_key: '',
		id: ''
	});

	const builtinIcons = {
		osm: MapIcon,
		wikipedia: BookOpenPageVariant,
		sunrise: WeatherSunset,
		overpass: MapSearch
	} as const;

	function handleImmichError(data: {
		code?: string;
		details?: string;
		detail?: string;
		fields?: { server_url?: string[]; api_key?: string[] };
	}) {
		if (data.code === 'immich.connection_failed') {
			return `${$t('immich.connection_error')}: ${data.details || data.detail}`;
		}
		if (data.code === 'immich.integration_exists') {
			return $t('immich.integration_already_exists');
		}
		if (data.code === 'immich.integration_missing') {
			return $t('immich.integration_not_found');
		}

		const errors: string[] = [];
		if (data.fields?.server_url) errors.push(`Server URL: ${data.fields.server_url.join(', ')}`);
		if (data.fields?.api_key) errors.push(`API Key: ${data.fields.api_key.join(', ')}`);
		return errors.length > 0
			? `${$t('immich.validation_error')}: ${errors.join('; ')}`
			: $t('immich.immich_error');
	}

	function immichRequestBody(isUpdate: boolean) {
		const apiKey = newImmichIntegration.api_key.trim();
		const body: { server_url: string; copy_locally: boolean; api_key?: string } = {
			server_url: newImmichIntegration.server_url,
			copy_locally: newImmichIntegration.copy_locally
		};
		// The saved key is not shown. A blank field on edit means leave it alone.
		if (!isUpdate || apiKey) body.api_key = apiKey;
		return body;
	}

	async function enableImmichIntegration() {
		const isUpdate = !!immichIntegration?.id;
		// One connection per user, at one address: create it, or change it in place.
		const url = '/api/integrations/immich/';
		const method = isUpdate ? 'PATCH' : 'POST';

		saving = true;
		try {
			const res = await fetch(url, {
				method,
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(immichRequestBody(isUpdate))
			});
			const data = await res.json();

			if (res.ok) {
				addToast('success', $t(isUpdate ? 'immich.immich_updated' : 'immich.immich_enabled'));
				immichIntegration = data;
				editing = null;
			} else {
				addToast('error', handleImmichError(data));
			}
		} catch {
			addToast('error', $t('immich.network_error'));
		} finally {
			saving = false;
		}
	}

	async function disableImmichIntegration() {
		if (!immichIntegration?.id) return;

		const res = await fetch('/api/integrations/immich/', {
			method: 'DELETE'
		});
		if (res.ok) {
			addToast('success', $t('immich.immich_disabled'));
			immichIntegration = null;
		} else {
			addToast('error', $t('immich.immich_error'));
		}
	}

	async function stravaAuthorizeRedirect() {
		const res = await fetch('/api/integrations/strava/authorize/', {
			method: 'GET',
			headers: { 'Content-Type': 'application/json' }
		});
		if (res.ok) {
			const data = await res.json();
			window.location.href = data.auth_url;
		} else {
			addToast('error', $t('strava.authorization_error'));
		}
	}

	async function stravaDisconnect() {
		const res = await fetch('/api/integrations/strava/', {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' }
		});
		if (res.ok) {
			addToast('success', $t('strava.disconnected'));
			stravaUserEnabled = false;
		} else {
			addToast('error', $t('strava.disconnect_error'));
		}
	}

	async function wandererDisconnect() {
		const res = await fetch('/api/integrations/wanderer/', {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' }
		});
		if (res.ok) {
			addToast('success', $t('wanderer.disconnected'));
			wandererEnabled = false;
			wandererIntegration = null;
		} else {
			addToast('error', $t('wanderer.disconnect_error'));
		}
	}

	function resetEndurainForm() {
		endurainServerUrl = '';
		endurainUsername = '';
		endurainPassword = '';
		endurainMfaCode = '';
		endurainMfaRequired = false;
		endurainMfaUsername = '';
		endurainMfaServerUrl = '';
		endurainMfaToken = '';
		endurainAuthStep = false;
	}

	function confirmEndurainServerUrl() {
		if (!endurainServerUrl.trim()) {
			addToast('error', $t('endurain.server_url_required'));
			return;
		}
		try {
			new URL(endurainServerUrl.trim());
		} catch {
			addToast('error', $t('endurain.server_url_required'));
			return;
		}
		endurainAuthStep = true;
	}

	function backToEndurainUrlStep() {
		endurainAuthStep = false;
		endurainMfaRequired = false;
		endurainMfaCode = '';
		endurainMfaToken = '';
		endurainUsername = '';
		endurainPassword = '';
	}

	async function connectEndurainPassword() {
		if (!endurainServerUrl || !endurainUsername || !endurainPassword) {
			addToast('error', $t('endurain.credentials_required'));
			return;
		}
		endurainConnecting = true;
		try {
			const res = await fetch('/api/integrations/endurain/connect/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					server_url: endurainServerUrl.trim(),
					username: endurainUsername,
					password: endurainPassword
				})
			});
			const data = await res.json();
			if (res.status === 202 && data.mfa_required) {
				endurainMfaRequired = true;
				endurainMfaUsername = data.username || endurainUsername;
				endurainMfaServerUrl = data.server_url || endurainServerUrl.trim();
				endurainMfaToken = data.mfa_token || '';
				addToast('info', $t('endurain.mfa_required'));
				return;
			}
			if (res.ok) {
				addToast('success', $t('endurain.connected'));
				endurainIntegration = data;
				endurainEnabled = true;
				editing = null;
			} else {
				addToast('error', apiErrorMessage(data, $t('endurain.connection_error')));
			}
		} catch {
			addToast('error', $t('endurain.connection_error'));
		} finally {
			endurainConnecting = false;
		}
	}

	async function verifyEndurainMfa() {
		if (!endurainMfaCode) {
			addToast('error', $t('endurain.mfa_code_required'));
			return;
		}
		if (!endurainMfaToken) {
			addToast('error', $t('endurain.connection_error'));
			return;
		}
		endurainConnecting = true;
		try {
			const res = await fetch('/api/integrations/endurain/mfa/', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					mfa_token: endurainMfaToken,
					mfa_code: endurainMfaCode
				})
			});
			const data = await res.json();
			if (res.ok) {
				addToast('success', $t('endurain.connected'));
				endurainIntegration = data;
				endurainEnabled = true;
				editing = null;
			} else {
				addToast('error', apiErrorMessage(data, $t('endurain.connection_error')));
			}
		} catch {
			addToast('error', $t('endurain.connection_error'));
		} finally {
			endurainConnecting = false;
		}
	}

	async function endurainDisconnect() {
		const res = await fetch('/api/integrations/endurain/', {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' }
		});
		if (res.ok) {
			addToast('success', $t('endurain.disconnected'));
			endurainEnabled = false;
			endurainIntegration = null;
			resetEndurainForm();
		} else {
			addToast('error', $t('endurain.disconnect_error'));
		}
	}

	async function enableWandererIntegration() {
		const isUpdate = !!wandererIntegration?.id;
		const apiKey = newWandererIntegration.api_key?.trim();
		const url = '/api/integrations/wanderer/';
		const method = isUpdate ? 'PATCH' : 'POST';

		saving = true;
		try {
			const res = await fetch(url, {
				method,
				headers: { 'Content-Type': 'application/json' },
				// A blank field on edit means leave the key alone.
				body: JSON.stringify({
					server_url: newWandererIntegration.server_url,
					...((!isUpdate || apiKey) && { api_key: apiKey })
				})
			});
			const responseData = await res.json();

			if (res.ok) {
				addToast('success', $t(isUpdate ? 'wanderer.updated' : 'wanderer.connected'));
				wandererIntegration = responseData;
				wandererEnabled = true;
				editing = null;
			} else {
				addToast('error', apiErrorMessage(responseData, $t('wanderer.connection_error')));
			}
		} catch {
			addToast('error', $t('wanderer.connection_error'));
		} finally {
			saving = false;
		}
	}
</script>

{#snippet manage(disconnect: () => void, service: 'immich' | 'wanderer' | 'strava' | 'endurain')}
	{#if service === 'immich' || service === 'wanderer'}
		<button
			type="button"
			class="btn btn-outline btn-sm"
			disabled={editing === service}
			onclick={() => edit(service)}
		>
			{$t('settings.integrations_hub.edit')}
		</button>
	{/if}
	<TestConnectionButton integration={service} />
	<button type="button" class="btn btn-outline btn-error btn-sm" onclick={disconnect}>
		{$t('settings.integrations_hub.disconnect')}
	</button>
{/snippet}

{#snippet connect(onclick: () => void, service?: string)}
	{#if !service || editing !== service}
		<button type="button" class="btn btn-sm btn-primary" {onclick}>
			{$t('settings.integrations_hub.connect')}
		</button>
	{/if}
{/snippet}

{#snippet formButtons(label: string, disabled: boolean, busy: boolean)}
	<div class="flex flex-wrap justify-end gap-2">
		<button type="button" class="btn btn-outline" disabled={busy} onclick={() => (editing = null)}>
			{$t('settings.integrations_hub.cancel')}
		</button>
		<button type="submit" class="btn btn-primary" disabled={disabled || busy}>
			{#if busy}<span class="loading loading-sm loading-spinner"></span>{/if}
			{label}
		</button>
	</div>
{/snippet}

{#snippet immichForm()}
	<form
		class="space-y-4"
		onsubmit={(e) => {
			e.preventDefault();
			void enableImmichIntegration();
		}}
	>
		<div>
			<label class="field-label" for="immich-server-url">{$t('immich.server_url')}</label>
			<input
				id="immich-server-url"
				type="url"
				required
				bind:value={newImmichIntegration.server_url}
				class="input w-full"
				placeholder="https://immich.example.com/api"
			/>
			{#if newImmichIntegration.server_url && !newImmichIntegration.server_url.endsWith('api')}
				<p class="mt-1 text-sm text-caution">{$t('immich.api_note')}</p>
			{/if}
			{#if isLocal(newImmichIntegration.server_url)}
				<p class="mt-1 text-sm text-caution">{$t('immich.localhost_note')}</p>
			{/if}
		</div>
		<div>
			<label class="field-label" for="immich-api-key">{$t('immich.api_key')}</label>
			<input
				id="immich-api-key"
				type="password"
				required={!immichIntegration}
				bind:value={newImmichIntegration.api_key}
				class="input w-full"
				placeholder={$t('immich.api_key_placeholder')}
				autocomplete="off"
			/>
			{#if immichIntegration}<p class="field-hint">{$t('immich.api_key_keep')}</p>{/if}
		</div>
		<label class="field-toggle">
			<input
				type="checkbox"
				bind:checked={newImmichIntegration.copy_locally}
				class="toggle toggle-primary"
			/>
			<span>
				<span class="font-semibold">{$t('immich.copy_locally')}</span>
				<span class="block text-sm text-base-content/70">{$t('immich.copy_locally_desc')}</span>
			</span>
		</label>
		{@render formButtons(
			$t(
				immichIntegration ? 'settings.integrations_hub.update' : 'settings.integrations_hub.connect'
			),
			false,
			saving
		)}
	</form>
{/snippet}

{#snippet wandererForm()}
	<form
		class="space-y-4"
		onsubmit={(e) => {
			e.preventDefault();
			void enableWandererIntegration();
		}}
	>
		<div>
			<label class="field-label" for="wanderer-server-url">{$t('wanderer.server_url')}</label>
			<input
				id="wanderer-server-url"
				type="url"
				required
				class="input w-full"
				placeholder="https://wanderer.example.com"
				bind:value={newWandererIntegration.server_url}
			/>
			{#if isLocal(newWandererIntegration.server_url)}
				<p class="mt-1 text-sm text-caution">{$t('wanderer.localhost_note')}</p>
			{/if}
		</div>
		<div>
			<label class="field-label" for="wanderer-api-key">{$t('wanderer.api_key')}</label>
			<input
				id="wanderer-api-key"
				type="password"
				required={!wandererIntegration}
				class="input w-full"
				placeholder={$t('wanderer.api_key_placeholder')}
				autocomplete="off"
				bind:value={newWandererIntegration.api_key}
			/>
			{#if wandererIntegration}<p class="field-hint">{$t('immich.api_key_keep')}</p>{/if}
		</div>
		{@render formButtons(
			$t(
				wandererIntegration
					? 'settings.integrations_hub.update'
					: 'settings.integrations_hub.connect'
			),
			false,
			saving
		)}
	</form>
{/snippet}

{#snippet endurainForm()}
	<form
		class="space-y-4"
		onsubmit={(e) => {
			e.preventDefault();
			if (!endurainAuthStep) confirmEndurainServerUrl();
			else if (endurainMfaRequired) void verifyEndurainMfa();
			else void connectEndurainPassword();
		}}
	>
		<div>
			<label class="field-label" for="endurain-server-url">{$t('endurain.server_url')}</label>
			<input
				id="endurain-server-url"
				type="url"
				required
				class="input w-full"
				placeholder="https://endurain.example.com"
				bind:value={endurainServerUrl}
				disabled={endurainAuthStep}
			/>
			{#if isLocal(endurainServerUrl)}
				<p class="mt-1 text-sm text-caution">{$t('endurain.localhost_note')}</p>
			{/if}
			{#if endurainAuthStep}
				<button
					type="button"
					class="mt-1 link text-sm link-primary"
					onclick={backToEndurainUrlStep}
					disabled={endurainConnecting}
				>
					{$t('endurain.change_server')}
				</button>
			{/if}
		</div>
		{#if endurainMfaRequired}
			<div>
				<label class="field-label" for="endurain-mfa-code">{$t('endurain.mfa_code')}</label>
				<input
					id="endurain-mfa-code"
					type="text"
					inputmode="numeric"
					autocomplete="one-time-code"
					class="input w-full"
					placeholder="123456"
					bind:value={endurainMfaCode}
				/>
			</div>
		{:else if endurainAuthStep}
			<div>
				<label class="field-label" for="endurain-username">{$t('endurain.username')}</label>
				<input
					id="endurain-username"
					type="text"
					class="input w-full"
					autocomplete="off"
					bind:value={endurainUsername}
				/>
			</div>
			<div>
				<label class="field-label" for="endurain-password">{$t('endurain.password')}</label>
				<input
					id="endurain-password"
					type="password"
					class="input w-full"
					autocomplete="off"
					bind:value={endurainPassword}
				/>
			</div>
		{/if}
		{@render formButtons(
			$t(
				!endurainAuthStep
					? 'endurain.continue'
					: endurainMfaRequired
						? 'endurain.verify_mfa'
						: 'settings.integrations_hub.connect'
			),
			!endurainServerUrl.trim(),
			endurainConnecting
		)}
	</form>
{/snippet}

<div class="space-y-4 sm:space-y-6">
	<SettingsCard
		icon={LinkVariant}
		title={$t('settings.integrations_hub.personal_title')}
		description={$t('settings.integrations_hub.personal_desc')}
	>
		<ul class="divide-y divide-base-300">
			<IntegrationRow
				name="Immich"
				logo={ImmichLogo}
				description={$t('immich.immich_integration_desc')}
				docs="{DOCS}/immich_integration.html"
				on={!!immichIntegration}
				detail={immichIntegration?.server_url}
				children={editing === 'immich' ? immichForm : undefined}
			>
				{#snippet actions()}
					{#if immichIntegration}{@render manage(disableImmichIntegration, 'immich')}
					{:else}{@render connect(() => edit('immich'), 'immich')}{/if}
				{/snippet}
			</IntegrationRow>
			<IntegrationRow
				name="Wanderer"
				logo={WandererLogoSrc}
				description={$t('wanderer.wanderer_integration_desc')}
				docs="{DOCS}/wanderer_integration.html"
				on={wandererEnabled}
				detail={wandererIntegration?.server_url}
				children={editing === 'wanderer' ? wandererForm : undefined}
			>
				{#snippet actions()}
					{#if wandererIntegration}{@render manage(wandererDisconnect, 'wanderer')}
					{:else}{@render connect(() => edit('wanderer'), 'wanderer')}{/if}
				{/snippet}
			</IntegrationRow>
			<IntegrationRow
				name="Endurain"
				logo={EndurainLogo}
				description={$t('endurain.endurain_integration_desc')}
				docs="{DOCS}/endurain_integration.html"
				on={endurainEnabled}
				detail={endurainIntegration
					? `${$t('endurain.connected_as', {
							values: { username: endurainIntegration.username || '—' }
						})}, ${endurainIntegration.server_url}`
					: undefined}
				children={editing === 'endurain' ? endurainForm : undefined}
			>
				{#snippet actions()}
					{#if endurainIntegration}{@render manage(endurainDisconnect, 'endurain')}
					{:else}{@render connect(() => edit('endurain'), 'endurain')}{/if}
				{/snippet}
			</IntegrationRow>
			{#if stravaGlobalEnabled}
				<IntegrationRow
					name="Strava"
					logo={StravaLogo}
					description={$t('strava.strava_integration_desc')}
					docs="{DOCS}/strava_integration.html"
					on={stravaUserEnabled}
				>
					{#snippet actions()}
						{#if stravaUserEnabled}{@render manage(stravaDisconnect, 'strava')}
						{:else}{@render connect(stravaAuthorizeRedirect)}{/if}
					{/snippet}
				</IntegrationRow>
			{/if}
		</ul>
	</SettingsCard>

	<SettingsCard
		icon={ServerIcon}
		title={$t('settings.integrations_hub.instance_title')}
		description={$t('settings.integrations_hub.instance_desc')}
	>
		<ul class="divide-y divide-base-300">
			<IntegrationRow
				name="Google Maps"
				logo={GoogleMapsLogo}
				description={$t('google_maps.google_maps_integration_desc')}
				docs="{DOCS}/google_maps_integration.html"
				on={googleMapsEnabled}
				onLabel={$t('settings.enabled')}
				offLabel={$t('settings.disabled')}
				detail={googleMapsEnabled || user.is_staff
					? undefined
					: $t('google_maps.google_maps_integration_desc_no_staff')}
			/>
			{#if !stravaGlobalEnabled}
				<IntegrationRow
					name="Strava"
					logo={StravaLogo}
					description={$t('strava.strava_integration_desc')}
					docs="{DOCS}/strava_integration.html"
					on={false}
					offLabel={$t('settings.disabled')}
					detail={user.is_staff
						? undefined
						: $t('google_maps.google_maps_integration_desc_no_staff')}
				/>
			{/if}
		</ul>
	</SettingsCard>

	<SettingsCard
		icon={Sparkles}
		title={$t('settings.integrations_hub.builtin_title')}
		description={$t('settings.integrations_hub.builtin_desc')}
	>
		<ul class="grid gap-x-6 gap-y-4 sm:grid-cols-2">
			{#each BUILTIN_INTEGRATIONS as integration (integration.id)}
				{@const Icon = builtinIcons[integration.icon]}
				<li class="flex items-start gap-3">
					<Icon class="mt-0.5 h-5 w-5 shrink-0 text-primary" />
					<div class="min-w-0">
						<p class="font-medium">{$t(integration.nameKey)}</p>
						<p class="text-sm text-base-content/70">{$t(integration.descriptionKey)}</p>
					</div>
				</li>
			{/each}
		</ul>
	</SettingsCard>
</div>
