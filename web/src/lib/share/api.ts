import { ApiError } from '$lib/api/client';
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

/** Save one photo. Fetched rather than handed to a plain link, because a link has no one to tell: the
 *  hub's only refusal on a download is a rate limit, and `<a download>` would quietly save that error
 *  as a file. Throws `ApiError`, so the page can say the hub's own words instead. */
export async function savePhoto(token: string, photo: string): Promise<void> {
	const response = await fetch(photoUrl(token, photo, 'download'));
	if (!response.ok) {
		const body = await response.json().catch(() => null);
		throw new ApiError(response.status, body?.detail ?? `That download didn't go through (${response.status}).`);
	}
	const named = /filename="?([^"]+)"?/.exec(response.headers.get('content-disposition') ?? '');
	const link = document.createElement('a');
	link.href = URL.createObjectURL(await response.blob());
	link.download = named?.[1] ?? 'photo.jpg';
	link.click();
	setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** The portfolio: events the owner made discoverable, no token needed. */
export const discoverable = () =>
	discoverableEventsApiDiscoverableGet({ throwOnError: true }) as unknown as Promise<DiscoverableEvent[]>;

/** The owner's website + Instagram, for the home page links. Either may be unset. */
export const profile = () =>
	publicProfileApiProfileGet({ throwOnError: true }) as unknown as Promise<ProfileOut>;
