import '$lib/api/client';
import { loginApiAuthLoginPost, logoutApiAuthLogoutPost, meApiAuthMeGet } from '$lib/api/hub/sdk.gen';

/** Who you are here, and whether this surface even has a login (the public/guest one does not). */
export const me = () => meApiAuthMeGet({ throwOnError: true });
export const login = (password: string) => loginApiAuthLoginPost({ body: { password }, throwOnError: true });
export const logout = () => logoutApiAuthLogoutPost({ throwOnError: true });
