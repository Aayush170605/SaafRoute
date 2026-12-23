"""Fills Keycloak with SaafRoute's settings. Safe to run again: it adds what is missing and updates the rest.

    .venv/bin/python deploy/keycloak/setup.py            start.sh runs this
    .venv/bin/python deploy/keycloak/setup.py --demo     also make three demo accounts (only on a laptop)

ADMIN_EMAIL and ADMIN_PASSWORD in .env are the login for Keycloak's own pages: http://localhost:8180

For Google sign-in, put GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env. Google asks for a redirect address. It is:
    http://localhost:8180/realms/saafroute/broker/google/endpoint
"""
import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")       # doesn't replace what start.sh already set
KEYCLOAK = os.environ.get("KEYCLOAK_URL", "http://localhost:8180")
WEB = os.environ.get("WEB_URL", "http://localhost:8000")
REALM = "saafroute"
ROLES = {"user": "Plan trips and report problems", "reviewer": "Approve or reject reported problems"}


def setting(name, otherwise=""):
    return (os.environ.get(name) or otherwise).strip()


def real_mail():
    """Does .env name a mail account that can reach real people? If not, Mailpit catches every message."""
    return setting("SMTP_HOST") not in ("", "127.0.0.1", "localhost")


def mail_settings():
    """"mailpit" is its name inside Compose."""
    if not real_mail():
        return {"host": "mailpit", "port": "1025", "from": "saafroute@localhost", "fromDisplayName": "SaafRoute"}
    port = setting("SMTP_PORT", "587")
    sender = setting("SMTP_FROM").rpartition("<")[2].rstrip(">")
    return {"host": setting("SMTP_HOST"), "port": port, "from": sender, "fromDisplayName": "SaafRoute", "auth": "true",
            "user": setting("SMTP_USER"), "password": setting("SMTP_PASSWORD"), "ssl": str(port == "465").lower(), "starttls": str(port != "465").lower()}


def realm_settings():
    return {
        "realm": REALM, "enabled": True, "displayName": "SaafRoute",
        "loginTheme": "saafroute",              # the look of the sign-in pages, from deploy/keycloak/theme
        "registrationAllowed": True, "registrationEmailAsUsername": True,
        # Both of these send an email. Without a real mail account it would never arrive, and people would be stuck.
        "verifyEmail": real_mail(), "resetPasswordAllowed": real_mail(),
        "rememberMe": True,
        "passwordPolicy": "",                   # any password is allowed, even "123" (D26). For a public server: "length(10) and notEmail"
        "bruteForceProtected": True,            # many wrong guesses in a row lock the account for a while
        "accessTokenLifespan": 300,             # 5 minutes: a stolen token is soon useless. The page renews it by itself
        "revokeRefreshToken": True,             # each renewal token works once
        "smtpServer": mail_settings(),
    }


def web_client():
    return {
        "clientId": "web", "name": "SaafRoute web page", "enabled": True, "protocol": "openid-connect",
        "publicClient": True,                   # code in a browser can't keep a secret, so PKCE protects it instead
        "standardFlowEnabled": True, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False,
        "redirectUris": [f"{WEB}/"], "webOrigins": [WEB],       # exact, so a code can't be sent to another site
        "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": f"{WEB}/"},
    }


# Puts our API's name in the token. The gateway refuses tokens made for anything else.
AUDIENCE = {"name": "saafroute-api", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
            "config": {"included.custom.audience": "saafroute-api", "access.token.claim": "true", "id.token.claim": "false"}}
DEMO = {"ravi@example.com": ["user"], "asha@example.com": ["user"], "reviewer@example.com": ["user", "reviewer"]}
DEMO_PASSWORD = "local-only-demo"


FIRST_ADMIN = ("admin", "local-only")   # Keycloak makes this one itself when its database is new


class Admin:
    def __init__(self, name, password):
        reply = requests.post(f"{KEYCLOAK}/realms/master/protocol/openid-connect/token", timeout=20, data={
            "grant_type": "password", "client_id": "admin-cli", "username": name, "password": password})
        if reply.status_code in (400, 401) and "invalid_grant" in reply.text:       # its words for a wrong name or password
            raise PermissionError("Keycloak doesn't know this admin")
        reply.raise_for_status()
        self.web = requests.Session()
        self.web.headers["Authorization"] = "Bearer " + reply.json()["access_token"]

    def __call__(self, method, path, body=None, missing_ok=False):
        reply = self.web.request(method, f"{KEYCLOAK}/admin/realms{path}", json=body, timeout=20)
        if missing_ok and reply.status_code == 404:
            return None
        if not reply.ok:
            raise SystemExit(f"Keycloak refused {method} {path}: {reply.status_code} {reply.text[:300]}")
        return reply.json() if reply.content else None


def open_admin():
    """Signs in as the admin from .env. The first time that account is missing, so it takes the place of Keycloak's first one."""
    name, password = setting("ADMIN_EMAIL", FIRST_ADMIN[0]), setting("ADMIN_PASSWORD", FIRST_ADMIN[1])
    try:
        return Admin(name, password)
    except PermissionError:
        first = Admin(*FIRST_ADMIN)
    people = "/master/users"
    find = f"{people}?username={quote(name)}&exact=true"
    if not first("GET", find):
        # Without a first and last name, Keycloak would ask for them at the first sign-in
        first("POST", people, {"username": name, "email": name if "@" in name else None, "emailVerified": True, "enabled": True,
                               "firstName": "SaafRoute", "lastName": "Admin"})
    there = f"{people}/{first('GET', find)[0]['id']}"
    first("PUT", f"{there}/reset-password", {"type": "password", "value": password, "temporary": False})
    first("POST", f"{there}/role-mappings/realm", [first("GET", "/master/roles/admin")])
    admin = Admin(name, password)       # only when the new one works, the old one goes
    if name.lower() != FIRST_ADMIN[0]:
        for old in admin("GET", f"{people}?username={FIRST_ADMIN[0]}&exact=true"):
            admin("DELETE", f"{people}/{old['id']}")
    return admin


def stop_waiting_for_email(admin, here):
    """Without real mail the confirmation email never arrives, so nobody may be left waiting for it (D25)."""
    for person in admin("GET", f"{here}/users?emailVerified=false&briefRepresentation=false&max=1000"):
        there, waiting_for = f"{here}/users/{person['id']}", person["requiredActions"]
        can_sign_in = admin("GET", f"{there}/credentials") or admin("GET", f"{there}/federated-identity")       # a password, or Google
        if "UPDATE_PASSWORD" in waiting_for and not can_sign_in:
            # They signed up while confirmation was on. Keycloak saves the password only after the link is opened, so this
            # account was never used and never can be, but it blocks the address. Remove it, so they can sign up again.
            admin("DELETE", there)
        elif "VERIFY_EMAIL" in waiting_for:
            person["requiredActions"] = [w for w in waiting_for if w != "VERIFY_EMAIL"]
            admin("PUT", there, person)


def main():
    here = f"/{REALM}"
    try:
        admin = open_admin()
    except PermissionError:
        if not requests.get(f"{KEYCLOAK}/realms/{REALM}", timeout=20).ok:
            raise SystemExit("Keycloak refused the admin login. Check ADMIN_EMAIL and ADMIN_PASSWORD in .env") from None
        # Everything was set up before, so SaafRoute works. Only new settings can't be written.
        print("Keycloak refused ADMIN_EMAIL and ADMIN_PASSWORD from .env, so its settings stay as they are. "
              "Put the earlier ones back, or change the password at http://localhost:8180 first")
        return
    if admin("GET", here, missing_ok=True):
        admin("PUT", here, realm_settings())
    else:
        admin("POST", "", realm_settings())

    for name, text in ROLES.items():
        if not admin("GET", f"{here}/roles/{name}", missing_ok=True):
            admin("POST", f"{here}/roles", {"name": name, "description": text})
    # Everyone who signs up gets "user". Only an admin can give "reviewer".
    everyone = admin("GET", here)["defaultRole"]["id"]
    admin("POST", f"{here}/roles-by-id/{everyone}/composites", [admin("GET", f"{here}/roles/user")])

    # Ask only for an email address. We never need a name.
    profile = admin("GET", f"{here}/users/profile")
    profile["attributes"] = [a for a in profile["attributes"] if a["name"] in ("username", "email")]
    admin("PUT", f"{here}/users/profile", profile)

    found = admin("GET", f"{here}/clients?clientId=web")
    if found:
        admin("PUT", f"{here}/clients/{found[0]['id']}", web_client())
    else:
        admin("POST", f"{here}/clients", web_client())
        found = admin("GET", f"{here}/clients?clientId=web")
    mappers = f"{here}/clients/{found[0]['id']}/protocol-mappers/models"
    if not any(m["name"] == AUDIENCE["name"] for m in admin("GET", mappers)):
        admin("POST", mappers, AUDIENCE)

    if setting("GOOGLE_CLIENT_ID") and setting("GOOGLE_CLIENT_SECRET"):
        google = {"alias": "google", "providerId": "google", "enabled": True, "trustEmail": True,       # Google has checked the address
                  "config": {"clientId": setting("GOOGLE_CLIENT_ID"), "clientSecret": setting("GOOGLE_CLIENT_SECRET"),
                             "defaultScope": "openid email", "syncMode": "IMPORT"}}
        there = f"{here}/identity-provider/instances"
        if admin("GET", f"{there}/google", missing_ok=True):
            admin("PUT", f"{there}/google", google)
        else:
            admin("POST", there, google)
        print("Sign-in is ready, with email or Google")
    else:
        print("Sign-in is ready, with email. (For Google, see deploy/keycloak/setup.py)")

    if not real_mail():
        stop_waiting_for_email(admin, here)

    if "--demo" in sys.argv:
        for email, roles in DEMO.items():
            if not admin("GET", f"{here}/users?email={email}&exact=true"):
                admin("POST", f"{here}/users", {"username": email, "email": email, "emailVerified": True, "enabled": True,
                                                "credentials": [{"type": "password", "value": DEMO_PASSWORD, "temporary": False}]})
            user = admin("GET", f"{here}/users?email={email}&exact=true")[0]["id"]
            admin("POST", f"{here}/users/{user}/role-mappings/realm", [admin("GET", f"{here}/roles/{r}") for r in roles])


if __name__ == "__main__":
    main()
