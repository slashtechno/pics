import '$lib/api/client';
import { healthApiHealthGet, loginApiAuthLoginPost, logoutApiAuthLogoutPost, meApiAuthMeGet } from '$lib/api/hub/sdk.gen';

/** Who you are here, whether this surface has a login (the public/guest one does not), and whether it offers single sign-on. */
export const me = () => meApiAuthMeGet({ throwOnError: true });
export const login = (password: string) => loginApiAuthLoginPost({ body: { password }, throwOnError: true });
export const logout = () => logoutApiAuthLogoutPost({ throwOnError: true });

/** What is wrong on the hub that the pages themselves wouldn't show. */
export const health = () => healthApiHealthGet({ throwOnError: true });
