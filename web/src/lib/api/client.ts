import { client as hub } from './hub/client.gen';
import { client as importer } from './importer/client.gen';

/** Every failed API call throws this. `detail` is the server's human-readable message. */
export class ApiError extends Error {
	constructor(
		public status: number,
		public detail: string
	) {
		super(detail);
	}
}

/** One FastAPI validation error, with the field it is about: `loc` is a path like ["body", "links", 0, "text"]. */
function validationMessage(e: { msg: string; loc: (string | number)[] }) {
	const field = e.loc.findLast((part) => typeof part === 'string');
	return field ? `${field}: ${e.msg}` : e.msg;
}

export function detailOf(body: unknown): string {
	if (body && typeof body === 'object' && 'detail' in body) {
		const d = (body as { detail: unknown }).detail;
		if (typeof d === 'string') return d;
		if (Array.isArray(d)) return d.map(validationMessage).join('; ');
	}
	if (body instanceof Error) return body.message;
	return 'Something went wrong'; // not one of our answers: a proxy's own error page, say
}

/** The error for a failed request. No `response` means the request never got an answer. */
export const apiError = (response: Response | undefined, body?: unknown) =>
	response ? new ApiError(response.status, detailOf(body)) : new ApiError(0, 'No connection. Try again.');

for (const c of [hub, importer]) {
	c.setConfig({ baseUrl: '', throwOnError: true });
	c.interceptors.error.use((error, response) => apiError(response, error));
}

/** The server refused because what you were looking at has changed (apply, empty trash, forget uploads). */
export const isConflict = (e: unknown) => e instanceof ApiError && e.status === 409;

export function errorMessage(e: unknown): string {
	return e instanceof ApiError ? e.detail : e instanceof Error ? e.message : String(e);
}
