import { notify } from '$lib/toast';

/** Copy text for the person to paste. Says so itself when it can't, and returns whether it worked. */
export async function copyText(text: string): Promise<boolean> {
	try {
		await navigator.clipboard.writeText(text);
		return true;
	} catch {
		// navigator.clipboard is missing on plain-http origins such as a LAN address.
		notify('error', "Couldn't copy: select the link and copy it by hand");
		return false;
	}
}
