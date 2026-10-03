import '$lib/api/client';
import { listEventsApiSecurityEventsGet } from '$lib/api/hub/sdk.gen';
import type { SecurityEventOut } from '$lib/api/hub/types.gen';

export type { SecurityEventOut };

export const listSecurityEvents = () => listEventsApiSecurityEventsGet({ query: { limit: 500 }, throwOnError: true });
