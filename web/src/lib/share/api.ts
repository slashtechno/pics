import '$lib/api/client';
import {
	discoverableEventsApiDiscoverableGet,
	eventInfoApiShareAddressGet,
	galleryApiShareAddressGalleryGet,
	publicProfileApiProfileGet,
	searchNumberApiShareAddressSearchNumberNumberGet,
	searchSelfieApiShareAddressSearchSelfiePost
} from '$lib/api/hub/sdk.gen';
import type { DiscoverableEvent, EventInfo, ProfileOut, SharePhoto } from '$lib/api/hub/types.gen';

export type { DiscoverableEvent, EventInfo, ProfileOut, SharePhoto };

export const eventInfo = (token: string) =>
	eventInfoApiShareAddressGet({ path: { address: token }, throwOnError: true });
export const searchSelfie = (token: string, selfie: File) =>
	searchSelfieApiShareAddressSearchSelfiePost({ path: { address: token }, body: { selfie }, throwOnError: true });
export const searchNumber = (token: string, number: string) =>
	searchNumberApiShareAddressSearchNumberNumberGet({ path: { address: token, number }, throwOnError: true });

export const gallery = (token: string) =>
	galleryApiShareAddressGalleryGet({ path: { address: token }, throwOnError: true });

export const photoUrl = (token: string, photo: string, variant: 'thumb' | 'view' | 'download') =>
	`/api/share/${encodeURIComponent(token)}/photos/${encodeURIComponent(photo)}/${variant}`;

/** The portfolio: events the owner made discoverable, no token needed. */
export const discoverable = () =>
	discoverableEventsApiDiscoverableGet({ throwOnError: true }) as unknown as Promise<DiscoverableEvent[]>;

/** The owner's website + Instagram, for the home page links. Either may be unset. */
export const profile = () =>
	publicProfileApiProfileGet({ throwOnError: true }) as unknown as Promise<ProfileOut>;
