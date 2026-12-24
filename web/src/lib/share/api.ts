import { apiError } from '$lib/api/client';
import { downloadName, saveUrl } from '$lib/download';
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

export const eventInfo = (address: string) =>
	eventInfoApiShareAddressGet({ path: { address }, throwOnError: true });
export const searchSelfie = (address: string, selfie: File) =>
	searchSelfieApiShareAddressSearchSelfiePost({ path: { address }, body: { selfie }, throwOnError: true });
export const searchNumber = (address: string, number: string) =>
	searchNumberApiShareAddressSearchNumberNumberGet({ path: { address, number }, throwOnError: true });

export const gallery = (address: string) =>
	galleryApiShareAddressGalleryGet({ path: { address }, throwOnError: true });

export const photoUrl = (address: string, photo: string, variant: 'thumb' | 'view' | 'download') =>
	`/api/share/${encodeURIComponent(address)}/photos/${encodeURIComponent(photo)}/${variant}`;

/** Save one photo. Fetched rather than handed to a plain link, because a link has no one to tell: the
 *  hub's only refusal on a download is a rate limit, and `<a download>` would quietly save that error
 *  as a file. Throws `ApiError`, so the page can say the hub's own words instead. */
export async function savePhoto(address: string, photo: string): Promise<void> {
	const response = await fetch(photoUrl(address, photo, 'download')).catch(() => undefined);
	if (!response?.ok) throw apiError(response, await response?.json().catch(() => null));
	const blob = await response.blob().catch(() => {
		throw apiError(undefined); // the connection dropped halfway
	});
	const blobUrl = URL.createObjectURL(blob);
	saveUrl(blobUrl, downloadName(response.headers.get('content-disposition')) ?? 'photo.jpg');
	setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}

/** The portfolio: events the owner made discoverable, no link needed. */
export const discoverable = () =>
	discoverableEventsApiDiscoverableGet({ throwOnError: true });

/** The owner's profile links, for the home page footer. */
export const profile = () =>
	publicProfileApiProfileGet({ throwOnError: true });
