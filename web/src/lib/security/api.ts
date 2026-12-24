import '$lib/api/client';
import { listEventsApiSecurityEventsGet } from '$lib/api/hub/sdk.gen';
import type { SecurityEventOut } from '$lib/api/hub/types.gen';

export type { SecurityEventOut };

/** The newest ones; the Security page's description says how many. */
export const listSecurityEvents = () => listEventsApiSecurityEventsGet({ query: { limit: 500 }, throwOnError: true });
