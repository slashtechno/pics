import '$lib/api/client';
import { changeSettingsApiSettingsPut, resetSettingsApiSettingsDelete, showSettingsApiSettingsGet } from '$lib/api/hub/sdk.gen';
import type { RuntimeOut } from '$lib/api/hub/types.gen';

/** The owner's runtime settings. These override the deploy-time config; losing the database reverts to it. */
export type RuntimeSettings = RuntimeOut;

export const getSettings = () => showSettingsApiSettingsGet({ throwOnError: true });
/** Forget every override, so the hub's config (file or environment) controls them again. */
export const resetSettings = () => resetSettingsApiSettingsDelete({ throwOnError: true });
export const saveSettings = (body: RuntimeOut) => changeSettingsApiSettingsPut({ body, throwOnError: true });