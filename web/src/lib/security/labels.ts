// Plain-language names for the kinds hub/security/log.py records
export const KIND_LABELS: Record<string, string> = {
	canary_link: 'Canary link opened (possible database leak)',
	login_new_ip: 'Login from a new IP address',
	login_failed: 'Wrong password',
	login_ok: 'Logged in',
	owner_blocked: 'Owner page requested through the public link (blocked)',
	bad_token: 'Invalid share or photo link',
	download: 'Photo downloaded',
	selfie_search: 'Selfie search',
	number_search: 'Jersey number search'
};

export const kindLabel = (kind: string) => KIND_LABELS[kind] ?? kind;
