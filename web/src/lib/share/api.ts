import '$lib/api/client';
import {
	eventInfoApiShareShareTokenGet,
	galleryApiShareShareTokenGalleryGet,
	searchNumberApiShareShareTokenSearchNumberNumberGet,
	searchSelfieApiShareShareTokenSearchSelfiePost
} from '$lib/api/hub/sdk.gen';
import type { EventInfo, SharePhoto } from '$lib/api/hub/types.gen';

export type { EventInfo, SharePhoto };

export const eventInfo = (token: string) =>
	eventInfoApiShareShareTokenGet({ path: { share_token: token }, throwOnError: true });
export const searchSelfie = (token: string, selfie: File) =>
	searchSelfieApiShareShareTokenSearchSelfiePost({ path: { share_token: token }, body: { selfie }, throwOnError: true });
export const searchNumber = (token: string, number: string) =>
	searchNumberApiShareShareTokenSearchNumberNumberGet({ path: { share_token: token, number }, throwOnError: true });

export const gallery = (token: string) =>
	galleryApiShareShareTokenGalleryGet({ path: { share_token: token }, throwOnError: true });

export const photoUrl = (token: string, photo: string, variant: 'thumb' | 'view' | 'download') =>
	`/api/share/${encodeURIComponent(token)}/photos/${encodeURIComponent(photo)}/${variant}`;

import { discoverableEventsApiDiscoverableGet } from '$lib/api/hub/sdk.gen';
import type { DiscoverableEvent } from '$lib/api/hub/types.gen';

export type { DiscoverableEvent };

/** The portfolio: events the owner made discoverable, no token needed. */
export const discoverable = () =>
	discoverableEventsApiDiscoverableGet({ throwOnError: true }) as unknown as Promise<DiscoverableEvent[]>;

import { publicProfileApiProfileGet } from '$lib/api/hub/sdk.gen';
import type { ProfileOut } from '$lib/api/hub/types.gen';

export type { ProfileOut };

/** The owner's website + Instagram, for the home page links. Either may be unset. */
export const profile = () =>
	publicProfileApiProfileGet({ throwOnError: true }) as unknown as Promise<ProfileOut>;
