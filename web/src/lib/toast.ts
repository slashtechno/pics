import { toast } from 'svelte-sonner';

export type Tone = 'success' | 'info' | 'warn' | 'error';

type Options = {
	/** Showing a toast with an id that is already up replaces it, so a repeating failure stays one toast. */
	id?: string;
	action?: { label: string; onClick: () => void };
};

/** The one way the app tells the user what just happened. */
export function notify(tone: Tone, text: string, description?: string, options: Options = {}) {
	const show = { success: toast.success, info: toast.info, warn: toast.warning, error: toast.error }[tone];
	show(text, { description, ...options });
}
