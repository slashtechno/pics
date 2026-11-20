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

export function detailOf(body: unknown): string {
	if (body && typeof body === 'object' && 'detail' in body) {
		const d = (body as { detail: unknown }).detail;
		if (typeof d === 'string') return d;
		if (Array.isArray(d)) return d.map((e) => e?.msg ?? String(e)).join('; ');
	}
	if (body instanceof Error) return body.message;
	return typeof body === 'string' && body ? body : 'Something went wrong';
}

for (const c of [hub, importer]) {
	c.setConfig({ baseUrl: '', throwOnError: true });
	c.interceptors.error.use((error, response) => new ApiError(response?.status ?? 0, detailOf(error)));
}

/** The server refused because what you were looking at has changed (apply, empty trash, forget uploads). */
export const isConflict = (e: unknown) => e instanceof ApiError && e.status === 409;

export function errorMessage(e: unknown): string {
	return e instanceof ApiError ? e.detail : e instanceof Error ? e.message : String(e);
}
