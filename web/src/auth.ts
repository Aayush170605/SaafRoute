// Signing in with Keycloak: the authorization code flow with PKCE.
//
// 1. We make a random secret, keep it here, and send Keycloak only its hash.
// 2. The person signs in on Keycloak's own page. We never see the password.
// 3. Keycloak sends them back with a short code. We swap the code and the secret for a token.
// Someone who steals the code can't use it, because they don't have the secret.
import { type User, UserManager, WebStorageStateStore } from "oidc-client-ts";

export type Person = { email: string; reviewer: boolean };
// testInbox: where to read emails when no real mail account is set up. Empty: emails are really sent.
export type SignIn = { possible: boolean; person: Person | null; testInbox: string };

let manager: UserManager | null = null;
let testInbox = "";
let listener: (s: SignIn) => void = () => {};

function describe(user: User | null): SignIn {
  if (!manager || !user || user.expired) return { possible: manager !== null, person: null, testInbox };
  return { possible: true, testInbox, person: { email: user.profile.email ?? "", reviewer: rolesIn(user.access_token).includes("reviewer") } };
}

// Only decides which buttons to show. The gateway checks the real token on every call.
export function rolesIn(accessToken: string): string[] {
  try {
    const middle = accessToken.split(".")[1]!.replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(middle)).realm_access?.roles ?? [];
  } catch {
    return [];
  }
}

async function start(): Promise<SignIn> {
  const config = await fetch("/api/config").then((r) => r.json());
  testInbox = config.test_inbox;
  if (!config.sign_in) return describe(null);
  const home = `${location.origin}/`;
  manager = new UserManager({
    authority: config.sign_in.issuer, client_id: config.sign_in.client, redirect_uri: home, post_logout_redirect_uri: home,
    response_type: "code", scope: "openid email", automaticSilentRenew: true,
    userStore: new WebStorageStateStore({ store: sessionStorage }), // gone when the tab closes
  });
  manager.events.addUserLoaded((u) => listener(describe(u)));
  manager.events.addUserUnloaded(() => listener(describe(null)));
  manager.events.addSilentRenewError(() => void forgetSignIn());
  const query = new URLSearchParams(location.search);
  if (query.has("state") && (query.has("code") || query.has("error"))) {
    try {
      await manager.signinCallback();
    } catch {
      // The person pressed back, or the code is too old. They can simply sign in again.
    } finally {
      history.replaceState(null, "", home); // take the code out of the address bar
    }
  }
  return describe(await manager.getUser());
}

let started: Promise<SignIn> | null = null;
export const startSignIn = () => (started ??= start().catch(() => describe(null))); // once, even if React asks twice

export function onSignInChange(tell: (s: SignIn) => void) { listener = tell; }

export async function token(): Promise<string | null> {
  await startSignIn();
  let user = (await manager?.getUser()) ?? null;
  if (user?.expired) user = await manager!.signinSilent().catch(() => null); // the laptop was asleep, for example
  return user?.access_token ?? null;
}

export const signIn = () => manager!.signinRedirect();
export const signUp = () => manager!.signinRedirect({ prompt: "create" }); // opens Keycloak's page for a new account at once
export const signOut = () => manager!.signoutRedirect();
export const forgetSignIn = async () => { await manager?.removeUser(); };
