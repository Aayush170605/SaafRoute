"""Emails a route to the person who asked for it (CP-17A)."""
import html
import os
import smtplib
import ssl
from email.message import EmailMessage

ESTIMATES = "Times, PM2.5, fumes and noise are estimates, and times don't include live traffic."


def write(address, sender, route, start_name, end_name, why):
    message = EmailMessage()
    message["To"], message["From"] = address, sender
    message["Subject"] = "Your SaafRoute trip"          # no place names, because subjects show on lock screens
    size = f"{round(route['minutes'])} min, {route['km']} km" + (f", via {route['via']}" if route["via"] else "")
    message.set_content(f"From: {start_name}\nTo: {end_name}\n{route['label']}: {size}\n\n{why}\n\n"
                        f"Open in Google Maps:\n{route['google']}\n{route['expect']}\n\n{ESTIMATES}\n")
    safe = {k: html.escape(str(v)) for k, v in {"start": start_name, "end": end_name, "label": route["label"], "size": size,
                                                "why": why, "link": route["google"], "expect": route["expect"], "note": ESTIMATES}.items()}
    # The colours of the app (web/src/palette.ts)
    message.add_alternative("""<div style="font:16px/1.5 system-ui,sans-serif;color:#1B2016;background:#FBF9CA;border-radius:20px;padding:12px 24px;max-width:480px">
<p>From: <b>{start}</b><br>To: <b>{end}</b><br>{label}: <b>{size}</b></p>
<p>{why}</p>
<p><a href="{link}" style="display:inline-block;padding:12px 22px;background:#9CB687;color:#1B2016;border-radius:24px;font-weight:600;text-decoration:none">Open in Google Maps</a></p>
<p>{expect}</p>
<p style="font-size:14px">{note}</p></div>""".format(**safe), subtype="html")
    return message


def is_set_up():
    return bool(os.environ.get("SMTP_HOST"))


def send(message):
    """Settings come from the environment. Only Mailpit on this laptop works without a password."""
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT") or 587)
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASSWORD")
    secure = ssl.create_default_context()
    with smtplib.SMTP_SSL(host, port, timeout=10, context=secure) if port == 465 else smtplib.SMTP(host, port, timeout=10) as server:
        if user:
            if port != 465:
                server.starttls(context=secure)         # never send a password over an open connection
            server.login(user, password or "")
        server.send_message(message)
