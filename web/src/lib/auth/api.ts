import '$lib/api/client';
import { loginApiAuthLoginPost, logoutApiAuthLogoutPost, meApiAuthMeGet } from '$lib/api/hub/sdk.gen';

export const me = async () => (await meApiAuthMeGet({ throwOnError: true })).owner;
export const login = (password: string) => loginApiAuthLoginPost({ body: { password }, throwOnError: true });
export const logout = () => logoutApiAuthLogoutPost({ throwOnError: true });
