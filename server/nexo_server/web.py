"""Web admin panel and API for the Nexo app."""
import html
import os
import re
import secrets
import string
import tempfile
import time

import segno
from aiohttp import web

from . import API_VERSION, MIN_CLIENT, gateway, i18n
from .i18n import _, exact
from .store import hash_password, new_totp_secret, password_policy, totp_match, totp_uri

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
COOKIE = "nexo_s"
ICONS = ["", "linux", "ubuntu", "windows", "server", "db", "web", "docker", "cloud", "firewall", "router",
         "vpn", "camera", "backup", "ai", "mail", "monitor", "prod", "test"]
WEB_FAILS = {}

# Where to get the Nexo app: without it users cannot connect with one click.
DOWNLOADS = {
    "linux_store": "https://snapcraft.io/nexo",
    "linux_cmd": "sudo snap install nexo",
    "windows_store": "https://apps.microsoft.com/detail/9pdvlkh7q281?mode=direct",
    "releases": "https://github.com/D4rksit3/nexo/releases/latest",
}


def to_int(v, default=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def e(x):
    """Escape a value and mark it so the panel translation leaves it alone (i18n.render)."""
    return i18n.DATA_OPEN + html.escape("" if x is None else str(x), quote=True) + i18n.DATA_CLOSE


def fmt_ts(ts):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"


def fmt_dur(a, b):
    if not a:
        return "—"
    d = int((b or time.time()) - a)
    return f"{d // 3600}h {d % 3600 // 60}m" if d >= 3600 else f"{d // 60}m {d % 60}s"


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


def temp_password():
    alpha = string.ascii_letters + string.digits
    while True:
        p = "".join(secrets.choice(alpha) for _ in range(14))
        if password_policy(p) is None:
            return p


CSS = """
:root{--bg:#0b0c0f;--panel:#111318;--surf:#16191f;--line:#22262e;--fg:#e6e8ec;--dim:#8a919e;--acc:#3ddc84;--bad:#ff6b7a;--warn:#f2c66d}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 Inter,"Inter Variable",system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
.layout{display:flex;min-height:100vh}
nav{width:220px;background:var(--panel);border-right:1px solid var(--line);padding:18px 12px;flex-shrink:0}
nav .brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:16px;padding:0 8px 18px}
nav .brand img{width:26px;height:26px}
nav a{display:block;color:var(--dim);padding:7px 10px;border-radius:7px;margin:1px 0}
nav a:hover{background:#1b1f26;color:var(--fg);text-decoration:none}
nav a.on{background:rgba(61,220,132,.12);color:var(--acc)}
nav .who{margin-top:24px;padding:10px;border-top:1px solid var(--line);color:var(--dim);font-size:12.5px}
main{flex:1;padding:28px 36px;max-width:1200px}
h1{font-size:22px;margin:0 0 4px;letter-spacing:-.3px}h2{font-size:15px;margin:28px 0 10px}
.sub{color:var(--dim);margin:0 0 22px}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:middle}
th{color:var(--dim);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.5px;background:#13161b}
tr:last-child td{border-bottom:none}
.mono{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:12.5px}
.pill{display:inline-block;padding:1px 8px;border-radius:9px;font-size:11.5px;background:#1d2128;color:var(--dim)}
.pill.ok{background:rgba(61,220,132,.14);color:var(--acc)}.pill.bad{background:rgba(255,107,122,.14);color:var(--bad)}
.pill.warn{background:rgba(242,198,109,.14);color:var(--warn)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:10px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card b{display:block;font-size:24px}.card span{color:var(--dim);font-size:12.5px}
form.inline{display:inline}
input,select,textarea{background:var(--surf);color:var(--fg);border:1px solid var(--line);border-radius:7px;padding:8px 10px;font:inherit;width:100%}
textarea{font-family:"JetBrains Mono",monospace;font-size:12px;min-height:110px}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--acc)}
input[type=checkbox]{width:auto}
label{display:block;color:var(--dim);font-size:12.5px;margin:12px 0 4px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:0 16px}
.box{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:20px 22px;max-width:720px}
button,.btn{background:#1d2128;color:var(--fg);border:1px solid var(--line);border-radius:7px;padding:7px 13px;font:inherit;cursor:pointer;display:inline-block}
button:hover,.btn:hover{background:#252a33;text-decoration:none}
button.primary{background:var(--acc);border-color:var(--acc);color:#06140c;font-weight:600}
button.danger{color:var(--bad)}.small,button.small,.btn.small{padding:3px 10px;font-size:12.5px;line-height:1.6}
div.actions{display:flex;gap:6px;flex-wrap:wrap}
td.actions{white-space:nowrap;text-align:right}td.actions>*{margin-left:6px;vertical-align:middle}
.flash{background:rgba(61,220,132,.1);border:1px solid rgba(61,220,132,.35);border-radius:9px;padding:10px 14px;margin-bottom:18px}
.flash.err{background:rgba(255,107,122,.1);border-color:rgba(255,107,122,.35)}
.center{min-height:100vh;display:flex;align-items:center;justify-content:center}
.login{width:380px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:30px 32px}
.login img{width:56px;height:56px;display:block;margin:0 auto 10px}
.login h1{text-align:center}.login .sub{text-align:center}
.login button{width:100%;margin-top:18px;padding:10px}
.qr{background:#fff;border-radius:10px;padding:10px;display:inline-block}
.muted{color:var(--dim)}code{background:#1a1e25;padding:1px 6px;border-radius:5px}
ol.steps{padding-left:20px;margin:0 0 16px}ol.steps li{margin:6px 0}
.cards.dl{grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}.cards.dl b{font-size:16px;margin-bottom:6px}
.cards.dl .card.mine{border-color:var(--acc)}.cards.dl p{margin:8px 0}
.cmd{background:#0b0c0f;border:1px solid var(--line);border-radius:6px;padding:6px 9px;margin:4px 0 8px;user-select:all}
a.primary-link{background:var(--acc);border-color:var(--acc);color:#06140c;font-weight:600}
.login h2{font-size:15px;margin:22px 0 8px}
.lang{margin-top:12px;font-size:12px;color:var(--dim)}.lang b{color:var(--fg)}nav .lang a{display:inline;padding:0;margin:0;color:var(--acc)}nav .lang a:hover{background:none}
.lang-float{position:fixed;top:14px;right:18px}
"""


def layout(req, title, body, active=""):
    u = req.get("user")
    nav = ""
    if u is not None:
        links = [("/", "Overview", "home"), ("/me", "My access", "me")]
        if u["role"] == "admin":
            links = [("/", "Overview", "home"), ("/sessions", "Sessions", "sessions"), ("/users", "Users", "users"),
                     ("/teams", "Teams", "teams"), ("/hosts", "Hosts", "hosts"), ("/audit", "Audit", "audit"),
                     ("/me", "My account", "me")]
        items = "".join(f'<a href="{h}" class="{"on" if k == active else ""}">{t}</a>' for h, t, k in links)
        nav = (f'<nav><div class="brand"><img src="/static/nexo.svg" alt="">{e(req.app["cfg"].org_name)}</div>{items}'
               f'<div class="who">{e(u["username"])} · {e(u["role"])}<form method="post" action="/logout">'
               f'<input type="hidden" name="csrf" value="{e(req.get("csrf"))}"><button class="small" style="margin-top:8px">'
               f'Log out</button></form>{lang_switch(req)}</div></nav>')
    flash = ""
    msg, kind = req.query.get("ok"), "ok"
    if not msg:
        msg, kind = req.query.get("err"), "err"
    if msg:
        flash = f'<div class="flash {"err" if kind == "err" else ""}">{e(exact(msg))}</div>'
    if not nav:
        body += f'<div class="lang-float">{lang_switch(req)}</div>'
    page = (f'<!doctype html><html lang="{i18n.get_lang()}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(exact(title))} · Nexo</title><link rel="icon" href="/static/nexo.svg"><style>{CSS}</style></head><body>'
            + (f'<div class="layout">{nav}<main>{flash}{body}</main></div>' if nav else f'{flash}{body}')
            + "</body></html>")
    resp = web.Response(content_type="text/html", text=i18n.render(page))
    if req.query.get("lang") in i18n.LANGS:
        resp.set_cookie("nexo_lang", req.query["lang"], max_age=365 * 86400, samesite="Lax", path="/")
    return resp


def lang_switch(req):
    """EN · ES switch: the chosen language is kept in a cookie."""
    cur = i18n.get_lang()
    return '<div class="lang">' + " · ".join(
        f'<b>{code.upper()}</b>' if code == cur else f'<a href="{req.path}?lang={code}">{code.upper()}</a>'
        for code in i18n.LANGS) + "</div>"


@web.middleware
async def lang_mw(req, handler):
    # the panel follows the browser; the app API answers in Spanish unless asked otherwise (the app is in Spanish)
    api = req.path.startswith("/api/")
    i18n.set_lang(i18n.pick_lang(None if api else req.query.get("lang"), None if api else req.cookies.get("nexo_lang"),
                                 req.headers.get("Accept-Language"), "es" if api else "en"))
    return await handler(req)


def csrf_input(req):
    return f'<input type="hidden" name="csrf" value="{e(req.get("csrf"))}">'


def redirect(path, ok=None, err=None):
    from urllib.parse import quote
    if ok:
        path += ("&" if "?" in path else "?") + "ok=" + quote(ok)
    if err:
        path += ("&" if "?" in path else "?") + "err=" + quote(err)
    raise web.HTTPSeeOther(path)


def client_ip(req):
    """With NEXO_TRUST_PROXY the LAST X-Forwarded-For address is used: the proxy adds it and the client
    cannot forge it (it can forge the earlier ones, which would dodge the attempt limit)."""
    if req.app["cfg"].trust_proxy:
        xf = req.headers.get("X-Forwarded-For", "")
        if xf:
            return xf.split(",")[-1].strip()
    return req.remote or ""


def too_many_fails(ip):
    now = time.time()
    if len(WEB_FAILS) > 10000:  # keep an IP sweep from growing the table without limit
        for k in [k for k, v in WEB_FAILS.items() if not v or now - v[-1] > 300]:
            WEB_FAILS.pop(k, None)
    lst = [t for t in WEB_FAILS.get(ip, []) if now - t < 300]
    WEB_FAILS[ip] = lst
    return len(lst) >= 8


# --- middleware: session, CSRF, permissions----------------------------------
@web.middleware
async def auth_mw(req, handler):
    store = req.app["store"]
    path = req.path
    if path.startswith(("/static/", "/api/", "/healthz", "/download", "/descargar")):
        return await handler(req)
    raw = req.cookies.get(COOKIE)
    u, row = store.token_user(raw, "web")
    if u is not None:
        req["user"], req["csrf"], req["token"] = u, row["csrf"], raw
    if path.startswith(("/login", "/setup-2fa")):
        return await handler(req)
    if u is None:
        raise web.HTTPSeeOther("/login")
    if req.method == "POST":
        data = await req.post()
        req["form"] = data
        if not secrets.compare_digest(data.get("csrf", ""), row["csrf"] or ""):
            raise web.HTTPForbidden(text=exact("Invalid CSRF token"))
    if u["must_change_pw"] and path not in ("/password", "/logout"):
        raise web.HTTPSeeOther("/password")
    admin_only = path.startswith(("/users", "/teams", "/hosts", "/sessions", "/audit"))
    if admin_only and u["role"] != "admin":
        raise web.HTTPForbidden(text=exact("Administrators only"))
    return await handler(req)


def set_cookie(req, resp, token, hours):
    resp.set_cookie(COOKIE, token, max_age=int(hours * 3600), httponly=True, samesite="Strict",
                    secure=req.app["cfg"].cookie_secure(req), path="/")


# --- login y 2FA -----------------------------------------------------------------
async def login_get(req):
    body = ('<div class="center"><form class="login" method="post" action="/login" autocomplete="off">'
            '<img src="/static/nexo.svg" alt=""><h1>Nexo</h1>'
            f'<p class="sub">{e(req.app["cfg"].org_name)} · managed access</p>'
            '<label>Username</label><input name="username" autofocus required>'
            '<label>Password</label><input name="password" type="password" required>'
            '<label>2FA code <span class="muted">(if you already set it up)</span></label>'
            '<input name="totp" inputmode="numeric" pattern="[0-9 ]*" maxlength="7" placeholder="123 456">'
            '<button class="primary">Log in</button>'
            '<p class="muted" style="text-align:center;font-size:12.5px;margin:16px 0 0">Don\'t have the app yet? '
            '<a href="/download">Download Nexo</a></p></form></div>')
    return layout(req, "Sign in", body)


async def login_post(req):
    store, cfg = req.app["store"], req.app["cfg"]
    ip = client_ip(req)
    if too_many_fails(ip):
        redirect("/login", err="Too many attempts. Wait a few minutes.")
    data = await req.post()
    u, err = store.check_login(data.get("username", ""), data.get("password", ""), data.get("totp", ""))
    if u is None:
        WEB_FAILS.setdefault(ip, []).append(time.time())
        store.audit(data.get("username", "")[:60], "web.login_failed", err, ip)
        redirect("/login", err=err)
    if not u["totp_enabled"]:
        tok, _x = store.issue_token(u["id"], "setup", 0.25, "web")
        resp = web.HTTPSeeOther("/setup-2fa")
        resp.set_cookie("nexo_setup", tok, max_age=900, httponly=True, samesite="Strict",
                        secure=cfg.cookie_secure(req), path="/")
        raise resp
    tok, _x = store.issue_token(u["id"], "web", cfg.web_hours, "web")
    store.run("UPDATE users SET last_login = ? WHERE id = ?", time.time(), u["id"])
    store.audit(u["username"], "web.login", "", ip)
    resp = web.HTTPSeeOther("/")
    set_cookie(req, resp, tok, cfg.web_hours)
    raise resp


async def setup_2fa(req):
    store, cfg = req.app["store"], req.app["cfg"]
    raw = req.cookies.get("nexo_setup")
    u, _row = store.token_user(raw, "setup")
    if u is None:
        redirect("/login", err="The 2FA setup expired; log in again")
    if req.method == "POST":
        data = await req.post()
        step = totp_match(u["totp_secret"], data.get("code", ""), u["totp_last_step"])
        if step is None:
            redirect("/setup-2fa", err="The code does not match. Check your phone's clock and try again.")
        store.run("UPDATE users SET totp_enabled = 1, totp_last_step = ? WHERE id = ?", step, u["id"])
        store.revoke_token(raw)
        store.audit(u["username"], "2fa.enabled", "", client_ip(req))
        tok, _x = store.issue_token(u["id"], "web", cfg.web_hours, "web")
        resp = web.HTTPSeeOther("/")
        set_cookie(req, resp, tok, cfg.web_hours)
        resp.del_cookie("nexo_setup", path="/")
        raise resp
    if not u["totp_secret"]:
        store.run("UPDATE users SET totp_secret = ? WHERE id = ?", new_totp_secret(), u["id"])
        u = store.user(u["id"])
    uri = totp_uri(u["totp_secret"], u["username"], f"Nexo {cfg.org_name}")
    qr = segno.make(uri, error="m").svg_inline(scale=5, dark="#0b0c0f", light="#ffffff")
    secret = " ".join(u["totp_secret"][i:i + 4] for i in range(0, len(u["totp_secret"]), 4))
    body = ('<div class="center"><form class="login" method="post" style="width:420px">'
            '<h1>Enable 2FA</h1><p class="sub">It is mandatory. Scan the code with Google Authenticator, '
            'Microsoft Authenticator or similar.</p>'
            f'<div style="text-align:center"><div class="qr">{qr}</div></div>'
            f'<p class="muted" style="text-align:center;font-size:12px">or type the key: <span class="mono">{e(secret)}</span></p>'
            '<label>6-digit code</label><input name="code" inputmode="numeric" autofocus required maxlength="7">'
            '<button class="primary">Enable and log in</button></form></div>')
    return layout(req, "2FA", body)


async def logout(req):
    req.app["store"].revoke_token(req["token"])
    resp = web.HTTPSeeOther("/login")
    resp.del_cookie(COOKIE, path="/")
    raise resp


async def password_page(req):
    store = req.app["store"]
    u = req["user"]
    if req.method == "POST":
        f = req["form"]
        from .store import verify_password
        if not verify_password(f.get("current", ""), u["pw_hash"]):
            redirect("/password", err="The current password is not correct")
        if f.get("new") != f.get("new2"):
            redirect("/password", err="The new passwords do not match")
        err = password_policy(f.get("new", ""))
        if err:
            redirect("/password", err=err)
        store.run("UPDATE users SET pw_hash = ?, must_change_pw = 0 WHERE id = ?", hash_password(f["new"]), u["id"])
        store.audit(u["username"], "password.changed", "", client_ip(req))
        redirect("/", ok="Password updated")
    forced = '<p class="flash">You must change the temporary password before continuing.</p>' if u["must_change_pw"] else ""
    body = (f'<h1>Change password</h1><p class="sub">At least 10 characters, with upper case, lower case and numbers.</p>{forced}'
            f'<form class="box" method="post">{csrf_input(req)}'
            '<label>Current password</label><input type="password" name="current" required>'
            '<label>New password</label><input type="password" name="new" required>'
            '<label>Repeat new password</label><input type="password" name="new2" required>'
            '<p><button class="primary">Save</button></p></form>')
    return layout(req, "Password", body, "me")


# --- resumen y "mi acceso" ---------------------------------------------------------
async def home(req):
    u = req["user"]
    if u["role"] != "admin":
        raise web.HTTPSeeOther("/me" + (f"?{req.query_string}" if req.query_string else ""))
    store = req.app["store"]
    live = gateway.live_sessions()
    n_users = store.one("SELECT COUNT(*) c FROM users")["c"]
    n_blocked = store.one("SELECT COUNT(*) c FROM users WHERE disabled = 1")["c"]
    n_hosts = store.one("SELECT COUNT(*) c FROM hosts")["c"]
    day = store.one("SELECT COUNT(*) c FROM sessions WHERE started > ?", time.time() - 86400)["c"]
    cards = (f'<div class="cards"><div class="card"><b>{len(live)}</b><span>live sessions</span></div>'
             f'<div class="card"><b>{day}</b><span>sessions in 24 h</span></div>'
             f'<div class="card"><b>{n_users}</b><span>{_("users ({n} blocked)", n=n_blocked)}</span></div>'
             f'<div class="card"><b>{n_hosts}</b><span>managed hosts</span></div></div>')
    body = (f'<h1>Overview</h1><p class="sub">SSH gateway at <span class="mono">{e(req.app["cfg"].public_host)}:'
            f'{req.app["cfg"].public_ssh_port}</span> · fingerprint <span class="mono">{e(req.app["fingerprint"])}</span></p>'
            + cards + "<h2>Live</h2>" + sessions_table(req, live_only=True) + "<h2>Recent activity</h2>"
            + audit_table(store.q("SELECT * FROM audit ORDER BY ts DESC LIMIT 12")))
    return layout(req, "Overview", body, "home")


def app_steps(cfg, where="below"):
    """How to connect the app to this organization (same on Ubuntu and Windows)."""
    return (f'<ol class="steps"><li><b>Install Nexo</b> on your computer (links {where}).</li>'
            '<li>Open Nexo and, in the left bar, go to <b>Organizations</b> (the building icon).</li>'
            '<li>Press <b>+</b> (<i>Connect to an organization</i>) and enter the address '
            f'<span class="mono">{e(cfg.public_url)}</span>, your username, your password and the 2FA code.</li>'
            '<li>Your hosts show up in the list: double-click to connect. Nexo never receives the server credentials.</li></ol>')


def download_cards():
    d = DOWNLOADS
    return ('<div class="cards dl">'
            '<div class="card" id="dl-linux"><b>Ubuntu / Linux</b>'
            f'<p><a class="btn primary-link" href="{d["linux_store"]}" target="_blank" rel="noopener">Snap Store</a></p>'
            f'<span>or in a terminal:</span><div class="mono cmd">{e(d["linux_cmd"])}</div>'
            f'<span>There is also a <a href="{d["releases"]}" target="_blank" rel="noopener">.deb</a>.</span></div>'
            '<div class="card" id="dl-windows"><b>Windows 10 / 11</b>'
            f'<p><a class="btn primary-link" href="{d["windows_store"]}" target="_blank" rel="noopener">Microsoft Store</a></p>'
            f'<span>or the <a href="{d["releases"]}" target="_blank" rel="noopener">.exe installer</a> '
            '(Nexo-nativo-Setup) if your computer has no Store.</span></div></div>')


async def download_page(req):
    cfg = req.app["cfg"]
    body = ('<div class="center"><div class="login" style="width:640px">'
            '<img src="/static/nexo.svg" alt=""><h1>Download Nexo</h1>'
            f'<p class="sub">To access the servers of <b>{e(cfg.org_name)}</b> you need the Nexo app, '
            'free and open source.</p>' + download_cards()
            + '<h2>After installing it</h2>' + app_steps(cfg, "above")
            + '<p class="muted" style="font-size:12.5px">Haven\'t activated your account yet? First log in to the '
            '<a href="/login">panel</a> with your temporary password: you will be asked to change it and enable 2FA.</p>'
            '<script>(function(){var w=/Windows/i.test(navigator.userAgent),c=document.querySelector(w?"#dl-windows":"#dl-linux");'
            'if(c){c.classList.add("mine");c.parentNode.prepend(c);}})();</script>'
            '</div></div>')
    return layout(req, "Download Nexo", body)


INVITATION = i18n.INVITATION


def invitation(cfg, username, password, full_name=""):
    """Text ready to send to the person by email or chat (in the panel language)."""
    return _(INVITATION, name=full_name or username, org=cfg.org_name, url=cfg.public_url, username=username,
             password=password, guide=cfg.public_url.rstrip("/") + "/download", **DOWNLOADS)


def invitation_page(req, u, password, title, note):
    cfg = req.app["cfg"]
    text = invitation(cfg, u["username"], password, u["full_name"])
    body = (f'<h1>{e(title)}</h1><p class="sub">{e(note)} The temporary password is shown <b>only this once</b>: '
            'it is not stored anywhere.</p>'
            '<div class="box" style="max-width:820px"><label>Invitation to send</label>'
            f'<textarea id="inv" readonly style="min-height:400px">{e(text)}</textarea>'
            '<div class="actions" style="margin-top:10px"><button class="primary" type="button" id="copy">Copy</button>'
            f'<a class="btn" href="/users/{u["id"]}">Go to user</a><a class="btn" href="/users">Back to users</a></div></div>'
            '<script>document.getElementById("copy").onclick=function(){var t=document.getElementById("inv");t.select();'
            'navigator.clipboard.writeText(t.value).then(()=>{this.textContent="Copied";});};</script>')
    resp = layout(req, title, body, "users")
    resp.headers["Cache-Control"] = "no-store"
    return resp


async def me(req):
    store, cfg = req.app["store"], req.app["cfg"]
    u = req["user"]
    hosts = store.allowed_hosts(u["id"])
    rows = "".join(
        f'<tr><td>{e(h["name"])}</td><td>{e(h["group"])}</td><td>'
        + " ".join(f'<span class="pill ok">{k}</span>' for k, v in (("terminal", h["perms"]["shell"]),
                                                                  ("sftp", h["perms"]["sftp"]),
                                                                  ("tunnels", h["perms"]["tunnel"])) if v)
        + f'</td><td class="mono">ssh -p {cfg.public_ssh_port} {e(u["username"])}:{e(h["name"])}@{e(cfg.public_host)}</td></tr>'
        for h in hosts) or '<tr><td colspan="4" class="muted">You have no hosts assigned yet.</td></tr>'
    body = (f'<h1>My access</h1><p class="sub">Hi {e(u["full_name"] or u["username"])}. These are the hosts you '
            'can access. The server keeps the credentials: they are never handed to you.</p>'
            '<table><tr><th>Host</th><th>Group</th><th>Permissions</th><th>From a terminal</th></tr>' + rows + '</table>'
            '<h2>With the Nexo app (recommended)</h2>' + app_steps(cfg) + download_cards()
            + '<h2>Security</h2><p><a class="btn" href="/password">Change password</a></p>')
    return layout(req, "My access", body, "me")


# --- sesiones -------------------------------------------------------------------
def sessions_table(req, live_only=False, limit=200):
    store = req.app["store"]
    live = gateway.live_sessions()
    if live_only:
        rows = [r for r in store.q("SELECT * FROM sessions WHERE ended IS NULL ORDER BY started DESC") if r["id"] in live]
    else:
        rows = store.q("SELECT * FROM sessions ORDER BY started DESC LIMIT ?", limit)
    if not rows:
        return '<p class="muted">No sessions.</p>'
    out = ['<table><tr><th>Started</th><th>Username</th><th>Host</th><th>Type</th><th>Duration</th>'
           '<th>Traffic</th><th>Source</th><th></th></tr>']
    for r in rows:
        is_live = r["id"] in live and not r["ended"]
        state = '<span class="pill ok">live</span>' if is_live else ""
        acts = ""
        if r["recording"]:
            acts += f'<a class="btn small" href="/sessions/{e(r["id"])}/play">View recording</a> '
        if is_live:
            acts += (f'<form class="inline" method="post" action="/sessions/{e(r["id"])}/kill">{csrf_input(req)}'
                     '<button class="small danger">Cut</button></form>')
        out.append(f'<tr><td>{fmt_ts(r["started"])} {state}</td><td>{e(r["username"])}</td><td>{e(r["host_name"])}</td>'
                   f'<td>{e(r["kind"])} <span class="muted mono">{e(r["detail"])[:40]}</span></td>'
                   f'<td>{fmt_dur(r["started"], r["ended"])}</td><td class="muted">↑{human(r["bytes_in"])} ↓{human(r["bytes_out"])}</td>'
                   f'<td class="mono muted">{e(r["client_ip"])}</td><td class="actions">{acts}</td></tr>')
    out.append("</table>")
    return "".join(out)


async def sessions(req):
    body = ('<h1>Sessions</h1><p class="sub">Terminal, commands, SFTP and tunnels that went through Nexo. '
            'Terminal sessions are recorded.</p>' + sessions_table(req))
    return layout(req, "Sessions", body, "sessions")


async def session_kill(req):
    sid = req.match_info["sid"]
    ok = gateway.kill_session(sid)
    req.app["store"].audit(req["user"]["username"], "admin.kill_session", sid, client_ip(req))
    redirect("/sessions", ok="Session cut" if ok else None, err=None if ok else "The session was no longer active")


async def session_play(req):
    store = req.app["store"]
    r = store.one("SELECT * FROM sessions WHERE id = ?", req.match_info["sid"])
    if r is None or not r["recording"]:
        raise web.HTTPNotFound()
    store.audit(req["user"]["username"], "admin.view_recording", r["id"], client_ip(req))
    body = (f'<h1>Recording</h1><p class="sub">{e(r["username"])} → {e(r["host_name"])} · {fmt_ts(r["started"])} · '
            f'{fmt_dur(r["started"], r["ended"])}</p><link rel="stylesheet" href="/static/asciinema-player.css">'
            '<div id="p"></div><script src="/static/asciinema-player.min.js"></script>'
            f'<script>AsciinemaPlayer.create("/sessions/{e(r["id"])}/cast",document.getElementById("p"),'
            '{fit:"width",theme:"monokai",idleTimeLimit:2,poster:"npt:0:3",terminalFontFamily:"JetBrains Mono,monospace"});</script>'
            f'<p><a class="btn" href="/sessions/{e(r["id"])}/cast" download>Download .cast</a></p>')
    return layout(req, "Recording", body, "sessions")


async def session_cast(req):
    store = req.app["store"]
    r = store.one("SELECT recording FROM sessions WHERE id = ?", req.match_info["sid"])
    if r is None or not r["recording"]:
        raise web.HTTPNotFound()
    path = os.path.join(store.data_dir, "recordings", os.path.basename(r["recording"]))
    if not os.path.exists(path):
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Content-Type": "application/x-asciicast", "Cache-Control": "no-store"})


# --- usuarios ---------------------------------------------------------------------
async def users(req):
    store = req.app["store"]
    live_users = {uid for uid, conns in gateway.LIVE.items() if conns}
    rows = []
    for u in store.q("SELECT * FROM users ORDER BY username"):
        teams = ", ".join(t["name"] for t in store.q(
            "SELECT t.name FROM teams t JOIN team_members m ON m.team_id = t.id WHERE m.user_id = ?", u["id"]))
        st = '<span class="pill bad">blocked</span>' if u["disabled"] else '<span class="pill ok">active</span>'
        if not u["totp_enabled"]:
            st += ' <span class="pill warn">no 2FA</span>'
        if u["id"] in live_users:
            st += ' <span class="pill ok">connected</span>'
        toggle = "Unblock" if u["disabled"] else "Block"
        rows.append(
            f'<tr><td><b>{e(u["username"])}</b><br><span class="muted">{e(u["full_name"])}</span></td><td>{e(u["role"])}</td>'
            f'<td>{e(teams)}</td><td>{st}</td><td class="muted">{fmt_ts(u["last_login"])}</td><td class="actions">'
            f'<form class="inline" method="post" action="/users/{u["id"]}/toggle">{csrf_input(req)}'
            f'<button class="small {"danger" if not u["disabled"] else ""}">{toggle}</button></form>'
            f'<a class="btn small" href="/users/{u["id"]}">Edit</a></td></tr>')
    body = ('<h1>Users</h1><p class="sub">Blocking cuts their sessions at once and revokes their tokens. '
            'No keys need to be changed on the servers.</p>'
            '<table><tr><th>Username</th><th>Role</th><th>Teams</th><th>Status</th><th>Last login</th><th></th></tr>'
            + "".join(rows) + '</table><h2>New user</h2>'
            f'<form class="box" method="post" action="/users/new">{csrf_input(req)}<div class="grid2">'
            '<div><label>Username</label><input name="username" required pattern="[A-Za-z0-9._-]{2,40}"></div>'
            '<div><label>Full name</label><input name="full_name"></div>'
            '<div><label>Role</label><select name="role"><option value="user">Regular user</option>'
            '<option value="admin">Administrator</option></select></div></div>'
            '<p class="muted">A temporary password is generated; on first login they will have to change it and enable 2FA.</p>'
            '<button class="primary">Create user</button></form>')
    return layout(req, "Users", body, "users")


async def user_new(req):
    store, f = req.app["store"], req["form"]
    name = f.get("username", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{2,40}", name):
        redirect("/users", err="Invalid username: 2 to 40 letters, numbers, dot, hyphen or underscore")
    if store.user_by_name(name):
        redirect("/users", err="That user already exists")
    pw = temp_password()
    uid = store.create_user(name, pw, "admin" if f.get("role") == "admin" else "user", f.get("full_name", ""))
    store.audit(req["user"]["username"], "admin.create_user", name, client_ip(req))
    # shown in the response, never in the URL (it would stay in the browser history and the proxy logs)
    return invitation_page(req, store.user(uid), pw, _("User {name} created", name=name),
                           _("Send them this invitation through a private channel."))


async def user_toggle(req):
    store = req.app["store"]
    uid = int(req.match_info["uid"])
    u = store.user(uid)
    if u is None:
        raise web.HTTPNotFound()
    if uid == req["user"]["id"]:
        redirect("/users", err="You cannot block yourself")
    new = 0 if u["disabled"] else 1
    store.run("UPDATE users SET disabled = ? WHERE id = ?", new, uid)
    msg = _("{name} unblocked", name=u["username"])
    if new:
        store.revoke_user_tokens(uid)
        n = gateway.kill_user(uid)
        msg = _("{name} blocked. Sessions cut: {n}", name=u["username"], n=n)
    store.audit(req["user"]["username"], "admin.block" if new else "admin.unblock", u["username"], client_ip(req))
    redirect("/users", ok=msg)


async def user_edit(req):
    store = req.app["store"]
    uid = int(req.match_info["uid"])
    u = store.user(uid)
    if u is None:
        raise web.HTTPNotFound()
    if req.method == "POST":
        f = req["form"]
        action = f.get("action")
        actor = req["user"]["username"]
        if action == "save":
            role = "admin" if f.get("role") == "admin" else "user"
            if uid == req["user"]["id"] and role != "admin":
                redirect(f"/users/{uid}", err="You cannot remove your own administrator role")
            store.run("UPDATE users SET full_name = ?, role = ? WHERE id = ?", f.get("full_name", ""), role, uid)
            store.run("DELETE FROM team_members WHERE user_id = ?", uid)
            valid = {t["id"] for t in store.q("SELECT id FROM teams")}
            for tid in {to_int(t) for t in f.getall("teams", [])} & valid:
                store.run("INSERT OR IGNORE INTO team_members (team_id, user_id) VALUES (?,?)", tid, uid)
            store.audit(actor, "admin.edit_user", u["username"], client_ip(req))
            redirect(f"/users/{uid}", ok="Saved")
        if action == "reset_pw":
            pw = temp_password()
            store.run("UPDATE users SET pw_hash = ?, must_change_pw = 1 WHERE id = ?", hash_password(pw), uid)
            store.revoke_user_tokens(uid)
            gateway.kill_user(uid, "reset")
            store.audit(actor, "admin.reset_password", u["username"], client_ip(req))
            return invitation_page(req, u, pw, _("Password of {name} reset", name=u["username"]),
                                   _("Their sessions were closed. Send them these details through a private channel."))
        if action == "reset_2fa":
            store.run("UPDATE users SET totp_enabled = 0, totp_secret = NULL, totp_last_step = 0 WHERE id = ?", uid)
            store.revoke_user_tokens(uid)
            gateway.kill_user(uid, "reset")
            store.audit(actor, "admin.reset_2fa", u["username"], client_ip(req))
            redirect(f"/users/{uid}", ok="2FA reset: they will set it up again on their next login")
        if action == "delete":
            if uid == req["user"]["id"]:
                redirect(f"/users/{uid}", err="You cannot delete yourself")
            gateway.kill_user(uid, "deleted")
            store.run("DELETE FROM grants WHERE subject = 'user' AND subject_id = ?", uid)
            store.run("DELETE FROM users WHERE id = ?", uid)
            store.audit(actor, "admin.delete_user", u["username"], client_ip(req))
            redirect("/users", ok=_("{name} deleted", name=u["username"]))
    member = {r["team_id"] for r in store.q("SELECT team_id FROM team_members WHERE user_id = ?", uid)}
    teams = "".join(f'<label style="display:inline-flex;gap:6px;margin-right:14px"><input type="checkbox" name="teams" '
                    f'value="{t["id"]}" {"checked" if t["id"] in member else ""}> {e(t["name"])}</label>'
                    for t in store.q("SELECT * FROM teams ORDER BY name")) or '<span class="muted">There are no teams.</span>'
    hosts = store.allowed_hosts(uid)
    hl = ", ".join(e(h["name"]) for h in hosts) or '<span class="muted">none</span>'
    body = (f'<h1>{e(u["username"])}</h1><p class="sub">Can access: {hl}</p>'
            f'<form class="box" method="post">{csrf_input(req)}<input type="hidden" name="action" value="save">'
            f'<label>Full name</label><input name="full_name" value="{e(u["full_name"])}">'
            '<label>Role</label><select name="role">'
            f'<option value="user" {"selected" if u["role"] == "user" else ""}>Regular user</option>'
            f'<option value="admin" {"selected" if u["role"] == "admin" else ""}>Administrator</option></select>'
            f'<label>Teams</label><div>{teams}</div><p><button class="primary">Save</button></p></form>'
            '<h2>Account security</h2><div class="actions">'
            + "".join(f'<form class="inline" method="post">{csrf_input(req)}<input type="hidden" name="action" value="{a}">'
                      f'<button class="{c}" onclick="return confirm(\'{q}\')">{t}</button></form>'
                      for a, t, c, q in (("reset_pw", "Reset password", "", "Generate a temporary password?"),
                                         ("reset_2fa", "Reset 2FA", "", "Reset this user 2FA?"),
                                         ("delete", "Delete user", "danger", "Delete permanently?")))
            + "</div>")
    return layout(req, u["username"], body, "users")


# --- equipos ----------------------------------------------------------------------
async def teams(req):
    store = req.app["store"]
    if req.method == "POST":
        f = req["form"]
        if f.get("action") == "new" and f.get("name", "").strip():
            try:
                store.run("INSERT INTO teams (name) VALUES (?)", f["name"].strip())
            except Exception:  # noqa: BLE001
                redirect("/teams", err="A team with that name already exists")
            store.audit(req["user"]["username"], "admin.create_team", f["name"].strip(), client_ip(req))
        elif f.get("action") == "delete":
            tid = to_int(f.get("id"))
            members = {r["user_id"] for r in store.q("SELECT user_id FROM team_members WHERE team_id = ?", tid)}
            for g in store.q("SELECT host_id FROM grants WHERE subject = 'team' AND subject_id = ?", tid):
                gateway.kill_host(g["host_id"], members, "team_deleted")
            store.run("DELETE FROM grants WHERE subject = 'team' AND subject_id = ?", tid)
            store.run("DELETE FROM teams WHERE id = ?", tid)
            store.audit(req["user"]["username"], "admin.delete_team", str(tid), client_ip(req))
        redirect("/teams", ok="Done")
    rows = []
    for t in store.q("SELECT * FROM teams ORDER BY name"):
        members = ", ".join(e(r["username"]) for r in store.q(
            "SELECT u.username FROM users u JOIN team_members m ON m.user_id = u.id WHERE m.team_id = ?", t["id"]))
        rows.append(f'<tr><td><b>{e(t["name"])}</b></td><td>{members or "—"}</td><td>'
                    f'<form class="inline" method="post">{csrf_input(req)}<input type="hidden" name="action" value="delete">'
                    f'<input type="hidden" name="id" value="{t["id"]}"><button class="small danger" '
                    'onclick="return confirm(\'Delete team?\')">Delete</button></form></td></tr>')
    body = ('<h1>Teams</h1><p class="sub">Group people (Support, Development, Vendor X) and grant host access '
            'per team. Members are assigned when editing each user.</p>'
            '<table><tr><th>Team</th><th>Members</th><th></th></tr>' + "".join(rows) + '</table>'
            f'<h2>New team</h2><form class="box" method="post">{csrf_input(req)}<input type="hidden" name="action" value="new">'
            '<label>Name</label><input name="name" required><p><button class="primary">Create</button></p></form>')
    return layout(req, "Teams", body, "teams")


# --- hosts y permisos ---------------------------------------------------------------
async def hosts(req):
    store = req.app["store"]
    rows = []
    for h in store.q("SELECT * FROM hosts ORDER BY grp, name"):
        n_grants = store.one("SELECT COUNT(*) c FROM grants WHERE host_id = ?", h["id"])["c"]
        rows.append(f'<tr><td><b>{e(h["name"])}</b><br><span class="muted">{e(h["grp"])}</span></td>'
                    f'<td class="mono">{e(h["username"])}@{e(h["address"])}:{h["port"]}</td>'
                    + (f'<td>{"key" if h["auth"] == "key" else "password"}</td>' if h["secret"] and h["username"] else
                       f'<td><span class="pill warn">{"no credential" if not h["secret"] else "username missing"}</span></td>') +
                    f'<td>{n_grants} rule(s)</td><td>{"yes" if h["record"] else "no"}</td>'
                    f'<td class="actions"><a class="btn small" href="/hosts/{h["id"]}">Edit and permissions</a></td></tr>')
    body = ('<h1>Hosts</h1><p class="sub">Servers Nexo gives access to. Credentials are stored encrypted '
            '(AES-256-GCM) and are never shown or handed to users.</p>'
            '<p class="actions" style="display:flex;gap:8px"><a class="btn" href="/hosts/new">+ New host</a>'
            '<a class="btn" href="/hosts/import">Import from MobaXterm, mRemoteNG, PuTTY…</a></p>'
            '<table><tr><th>Host</th><th>Target</th><th>Credential</th><th>Access</th><th>Records</th><th></th></tr>'
            + "".join(rows) + "</table>")
    return layout(req, "Hosts", body, "hosts")


def host_form(req, h=None):
    h = h or {}
    v = lambda k, d="": e(h[k]) if h and h[k] is not None else d  # noqa: E731
    icons = "".join(f'<option value="{i}" {"selected" if h and h["icon"] == i else ""}>{i or "—"}</option>' for i in ICONS)
    has_secret = bool(h and h["secret"])
    return (f'<form class="box" method="post">{csrf_input(req)}<input type="hidden" name="action" value="save"><div class="grid2">'
            f'<div><label>Name</label><input name="name" required value="{v("name")}"></div>'
            f'<div><label>Group</label><input name="grp" value="{v("grp")}" placeholder="Production, Linux…"></div>'
            f'<div><label>Address (IP or DNS)</label><input name="address" required value="{v("address")}"></div>'
            f'<div><label>Port</label><input name="port" type="number" value="{v("port", "22")}"></div>'
            f'<div><label>Username on the server</label><input name="username" required value="{v("username")}"></div>'
            '<div><label>Authentication</label><select name="auth">'
            f'<option value="key" {"selected" if not h or h["auth"] == "key" else ""}>Private key</option>'
            f'<option value="password" {"selected" if h and h["auth"] == "password" else ""}>Password</option></select></div>'
            f'</div><label>Private key or password {"(leave empty to keep the current one)" if has_secret else ""}</label>'
            '<textarea name="secret" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----  …  or the password"></textarea>'
            f'<div class="grid2"><div><label>Icon</label><select name="icon">{icons}</select></div>'
            f'<div><label>Record sessions</label><select name="record"><option value="1">Yes</option>'
            f'<option value="0" {"selected" if h and not h["record"] else ""}>No</option></select></div></div>'
            f'<label>Notes</label><input name="notes" value="{v("notes")}">'
            '<p><button class="primary">Save</button></p></form>')


async def host_new(req):
    if req.method == "POST":
        return await _save_host(req, None)
    return layout(req, "New host", '<h1>New host</h1><p class="sub">After saving it, choose who can '
                  'access it.</p>' + host_form(req), "hosts")


async def _save_host(req, hid):
    store, f = req.app["store"], req["form"]
    name, address, user = f.get("name", "").strip(), f.get("address", "").strip(), f.get("username", "").strip()
    if not (name and address and user):
        redirect(req.path, err="Required fields are missing")
    port = to_int(f.get("port"), 22)
    if not 0 < port < 65536:
        redirect(req.path, err="Invalid port")
    secret = f.get("secret", "")
    auth = "password" if f.get("auth") == "password" else "key"
    if auth == "key" and secret.strip():
        import asyncssh
        try:
            asyncssh.import_private_key(secret.strip())
        except Exception:  # noqa: BLE001
            redirect(req.path, err="The private key is not valid (does it have a passphrase? remove it before uploading)")
        secret = secret.strip() + "\n"
    try:
        if hid is None:
            hid = store.run("INSERT INTO hosts (name, grp, address, port, username, auth, icon, notes, record, created)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?)", name, f.get("grp", "").strip(), address, port, user, auth,
                            f.get("icon", ""), f.get("notes", ""), 0 if f.get("record") == "0" else 1, time.time())
            action = "admin.create_host"
        else:
            old = store.one("SELECT address, port FROM hosts WHERE id = ?", hid)
            store.run("UPDATE hosts SET name=?, grp=?, address=?, port=?, username=?, auth=?, icon=?, notes=?, record=? WHERE id=?",
                      name, f.get("grp", "").strip(), address, port, user, auth, f.get("icon", ""), f.get("notes", ""),
                      0 if f.get("record") == "0" else 1, hid)
            if old and (old["address"], old["port"]) != (address, port):
                store.run("UPDATE hosts SET host_key = NULL WHERE id = ?", hid)
            action = "admin.edit_host"
    except Exception:  # noqa: BLE001
        redirect(req.path, err="A host with that name already exists")
    if secret.strip():
        store.run("UPDATE hosts SET secret = ? WHERE id = ?", store.seal(hid, secret), hid)
    store.audit(req["user"]["username"], action, name, client_ip(req))
    redirect(f"/hosts/{hid}", ok="Host saved")


async def host_edit(req):
    store = req.app["store"]
    hid = int(req.match_info["hid"])
    h = store.one("SELECT * FROM hosts WHERE id = ?", hid)
    if h is None:
        raise web.HTTPNotFound()
    if req.method == "POST":
        f = req["form"]
        a = f.get("action")
        actor = req["user"]["username"]
        if a == "save":
            return await _save_host(req, hid)
        if a == "grant":
            subj, _sep, sid = f.get("subject", "").partition(":")
            sid = to_int(sid)
            exists = (store.user(sid) if subj == "user" else
                      store.one("SELECT id FROM teams WHERE id = ?", sid) if subj == "team" else None)
            if exists is None:
                redirect(f"/hosts/{hid}", err="Choose a person or a team")
            store.run("INSERT INTO grants (subject, subject_id, host_id, shell, sftp, tunnel) VALUES (?,?,?,?,?,?) "
                      "ON CONFLICT(subject, subject_id, host_id) DO UPDATE SET shell=excluded.shell, sftp=excluded.sftp, "
                      "tunnel=excluded.tunnel", subj, int(sid), hid, int("shell" in f), int("sftp" in f), int("tunnel" in f))
            store.audit(actor, "admin.grant_access", f"{subj}:{sid} -> {h['name']}", client_ip(req))
            redirect(f"/hosts/{hid}", ok="Access updated")
        if a == "revoke":
            g = store.one("SELECT * FROM grants WHERE id = ? AND host_id = ?", to_int(f.get("gid")), hid)
            if g:
                store.run("DELETE FROM grants WHERE id = ?", g["id"])
                if g["subject"] == "user":
                    who = {g["subject_id"]}
                else:
                    who = {r["user_id"] for r in store.q("SELECT user_id FROM team_members WHERE team_id = ?",
                                                         g["subject_id"])}
                # only cut those who have no access through another rule
                who = {uid for uid in who if not any(store.perms(uid, hid).values())}
                gateway.kill_host(hid, who, "revoked_host")
            store.audit(actor, "admin.revoke_access", f"{h['name']}", client_ip(req))
            redirect(f"/hosts/{hid}", ok="Access removed")
        if a == "forget_key":
            store.run("UPDATE hosts SET host_key = NULL WHERE id = ?", hid)
            store.audit(actor, "admin.forget_fingerprint", h["name"], client_ip(req))
            redirect(f"/hosts/{hid}", ok="Fingerprint forgotten: the next one will be accepted")
        if a == "delete":
            gateway.kill_host(hid, None, "host_deleted")
            store.run("DELETE FROM hosts WHERE id = ?", hid)
            store.audit(actor, "admin.delete_host", h["name"], client_ip(req))
            redirect("/hosts", ok=_("{name} deleted", name=h["name"]))
    grants = []
    for g in store.q("SELECT * FROM grants WHERE host_id = ?", hid):
        if g["subject"] == "user":
            s = store.user(g["subject_id"])
            who = f'👤 {e(s["username"]) if s else "?"}'
        else:
            t = store.one("SELECT name FROM teams WHERE id = ?", g["subject_id"])
            who = f'👥 {e(t["name"]) if t else "?"}'
        perms = " ".join(f'<span class="pill ok">{n}</span>' for n, k in (("terminal", "shell"), ("sftp", "sftp"),
                                                                         ("tunnels", "tunnel")) if g[k])
        grants.append(f'<tr><td>{who}</td><td>{perms}</td><td><form class="inline" method="post">{csrf_input(req)}'
                      f'<input type="hidden" name="action" value="revoke"><input type="hidden" name="gid" value="{g["id"]}">'
                      '<button class="small danger">Remove</button></form></td></tr>')
    subjects = "".join(f'<option value="user:{u["id"]}">👤 {e(u["username"])}</option>'
                       for u in store.q("SELECT * FROM users ORDER BY username"))
    subjects += "".join(f'<option value="team:{t["id"]}">👥 {e(t["name"])}</option>'
                        for t in store.q("SELECT * FROM teams ORDER BY name"))
    body = (f'<h1>{e(h["name"])}</h1><p class="sub">Server fingerprint: <span class="mono">{e(h["host_key"]) if h["host_key"] else "not connected yet"}</span></p>'
            '<h2>Who can access</h2><table><tr><th>Person or team</th><th>Permissions</th><th></th></tr>'
            + ("".join(grants) or '<tr><td colspan="3" class="muted">Nobody yet.</td></tr>') + '</table>'
            f'<form class="box" method="post" style="margin-top:12px">{csrf_input(req)}<input type="hidden" name="action" value="grant">'
            f'<label>Grant access to</label><select name="subject">{subjects}</select><div style="margin-top:10px">'
            '<label style="display:inline-flex;gap:6px;margin-right:16px"><input type="checkbox" name="shell" checked> Terminal</label>'
            '<label style="display:inline-flex;gap:6px;margin-right:16px"><input type="checkbox" name="sftp" checked> SFTP</label>'
            '<label style="display:inline-flex;gap:6px"><input type="checkbox" name="tunnel"> Tunnels (-L / -D)</label></div>'
            '<p><button class="primary">Grant access</button></p></form>'
            '<h2>Host details</h2>' + host_form(req, h)
            + '<h2>Danger zone</h2><div class="actions">'
            f'<form class="inline" method="post">{csrf_input(req)}<input type="hidden" name="action" value="forget_key">'
            '<button onclick="return confirm(\'Accept a new fingerprint? Only do it if you reinstalled the server.\')">'
            'Forget fingerprint</button></form>'
            f'<form class="inline" method="post">{csrf_input(req)}<input type="hidden" name="action" value="delete">'
            '<button class="danger" onclick="return confirm(\'Delete the host and its permissions?\')">Delete host</button></form></div>')
    return layout(req, h["name"], body, "hosts")


# --- import hosts from other apps ------------------------------------------------------
def _importers():
    """The same reader the Nexo app uses (nexo/importers.py). The Docker image copies it as
    nexo_server/importers.py; when running from the repo it is loaded from ../nexo."""
    try:
        from . import importers  # noqa: PLC0415
        return importers
    except ImportError:
        import importlib.util  # noqa: PLC0415
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "nexo", "importers.py")
        spec = importlib.util.spec_from_file_location("nexo_importers", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


IMPORT_SOURCES = (("", "Detect from the file"), ("mobaxterm", "MobaXterm (.mxtsessions, MobaXterm.ini)"),
                  ("mremoteng", "mRemoteNG (confCons.xml)"), ("putty", "PuTTY (.reg exported from the registry)"),
                  ("kitty", "KiTTY (.reg)"), ("remmina", "Remmina (.remmina)"))


def import_entries(store, entries, source_label, shared=None, team_id=None, perms=(1, 1, 0)):
    """Create SSH hosts from importer entries. Return (created, duplicates, without_credential, not_ssh)."""
    created, dup, nocred, other = [], [], [], {}
    for en in entries:
        if en["protocol"] != "ssh":
            other.setdefault(en["protocol"].upper(), []).append(en["name"])
            continue
        if not en["host"]:
            continue
        user = en["user"] or (shared or {}).get("user") or ""
        same = store.one("SELECT name FROM hosts WHERE address = ? AND port = ? AND username = ?",
                         en["host"], en["port"], user)
        if same:
            dup.append(_("{a} → already exists as {b}", a=en["name"], b=same["name"]))
            continue
        name, n = en["name"][:80] or en["host"], 2
        while store.one("SELECT id FROM hosts WHERE name = ?", name):
            name, n = f'{en["name"][:74]} ({n})', n + 1
        grp = " / ".join([source_label, *en["path"]])[:120]
        if en["password"]:
            auth, secret = "password", en["password"]
        elif shared and shared.get("secret"):
            auth, secret = shared["auth"], shared["secret"]
        else:
            auth, secret = "key", ""
        hid = store.run("INSERT INTO hosts (name, grp, address, port, username, auth, icon, notes, record, created)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?)", name, grp, en["host"], en["port"], user, auth, "",
                        (en["notes"] or "")[:500], 1, time.time())
        if secret:
            store.run("UPDATE hosts SET secret = ? WHERE id = ?", store.seal(hid, secret), hid)
        if not secret or not user:
            nocred.append(_("{name} (username missing)", name=name) if not user else name)
        if team_id:
            store.run("INSERT OR IGNORE INTO grants (subject, subject_id, host_id, shell, sftp, tunnel) "
                      "VALUES ('team',?,?,?,?,?)", team_id, hid, *perms)
        created.append(name)
    return created, dup, nocred, other


async def host_import(req):
    store = req.app["store"]
    teams = store.q("SELECT * FROM teams ORDER BY name")
    if req.method == "POST":
        f = req["form"]
        up = f.get("file")
        if not hasattr(up, "file"):
            redirect("/hosts/import", err="Choose the file exported from the other app")
        imp = _importers()
        fname = os.path.basename(up.filename or "connections")
        raw = up.file.read()
        # written to a private temporary folder only while it is read, and deleted afterwards
        with tempfile.TemporaryDirectory(dir=store.data_dir) as tmp:
            path = os.path.join(tmp, re.sub(r"[^A-Za-z0-9._-]", "_", fname)[-80:] or "connections")
            with open(path, "wb") as fh:
                fh.write(raw)
            source = f.get("source") or imp.guess_source(path)
            if source not in {k for k, _ in IMPORT_SOURCES if k}:
                redirect("/hosts/import", err="That file was not recognized. Choose the source program in the list.")
            try:
                entries, warnings = imp.read_source(source, [path], f.get("mr_password") or None)
            except imp.NeedsPassword as ex:
                redirect("/hosts/import", err=("The mRemoteNG master password is not correct" if ex.wrong else
                                               "That mRemoteNG file is protected: upload it again with its master password"))
            except imp.ImportError_ as ex:
                redirect("/hosts/import", err=i18n.importer_en(str(ex)))
            except Exception:  # noqa: BLE001
                redirect("/hosts/import", err="The file could not be read. Is it the one that app exports?")
        shared = None
        secret = f.get("secret", "")
        if secret.strip():
            auth = "password" if f.get("auth") == "password" else "key"
            if auth == "key":
                import asyncssh  # noqa: PLC0415
                try:
                    asyncssh.import_private_key(secret.strip())
                except Exception:  # noqa: BLE001
                    redirect("/hosts/import", err="The shared private key is not valid (does it have a passphrase? remove it first)")
                secret = secret.strip() + "\n"
            shared = {"auth": auth, "secret": secret, "user": f.get("user", "").strip()}
        elif f.get("user", "").strip():
            shared = {"user": f.get("user", "").strip()}
        team = to_int(f.get("team"))
        team_id = team if any(t["id"] == team for t in teams) else None
        label = imp.SOURCES.get(source, source)
        created, dup, nocred, other = import_entries(store, entries, label, shared, team_id)
        store.audit(req["user"]["username"], "admin.import_hosts",
                    f"{label}: {len(created)} created, {len(dup)} duplicates, {len(nocred)} without credential", client_ip(req))

        def lst(title, items, cls=""):
            if not items:
                return ""
            return (f'<h2>{e(_(title))} ({len(items)})</h2><p class="{cls}">' + ", ".join(e(i) for i in items[:200])
                    + ("…" if len(items) > 200 else "") + "</p>")
        skipped = [_("{n} of type {kind}: {names}", n=len(v), kind=k, names=", ".join(v[:8]) + ("…" if len(v) > 8 else ""))
                   for k, v in other.items()]
        body = (f'<h1>Import from {e(label)}</h1><p class="sub">{len(created)} new host(s) in the group '
                f'<b>{e(label)}</b>' + (", with access for the chosen team" if team_id and created else "") + '.</p>'
                + lst("Created", created)
                + lst("No credential: add it to each host before granting access", nocred, "flash err")
                + lst("Already existed (left untouched)", dup, "muted")
                + lst("Not imported: the Nexo Server gateway only handles SSH", skipped, "muted")
                + lst("Reader warnings", [i18n.importer_text(w) for w in warnings if w], "muted")
                + '<p><a class="btn" href="/hosts">Go to hosts</a></p>')
        return layout(req, "Import results", body, "hosts")
    opts = "".join(f'<option value="{k}">{e(exact(t))}</option>' for k, t in IMPORT_SOURCES)
    topts = '<option value="">— none —</option>' + "".join(
        f'<option value="{t["id"]}">{e(t["name"])}</option>' for t in teams)
    body = ('<h1>Import hosts</h1><p class="sub">Bring in the SSH connections your team already has in another app. '
            'They go into a group named after that app. RDP, VNC and other types are listed but not '
            'imported, because the gateway only handles SSH. Duplicates (same address, port and username) are skipped.</p>'
            f'<form class="box" method="post" enctype="multipart/form-data" style="max-width:820px">{csrf_input(req)}'
            '<label>Exported file</label><input type="file" name="file" required '
            'accept=".mxtsessions,.ini,.xml,.reg,.remmina">'
            f'<label>Source program</label><select name="source">{opts}</select>'
            '<label>mRemoteNG master password <span class="muted">(only if you set one; not needed with the default)</span></label>'
            '<input type="password" name="mr_password" autocomplete="off">'
            '<h2>Shared credential <span class="muted" style="font-weight:400">(optional)</span></h2>'
            '<p class="muted">MobaXterm and PuTTY do not export passwords or keys. If these servers use the same key '
            '(or password), upload it here and it is applied to those without their own. The ones that come with mRemoteNG are kept.</p>'
            '<div class="grid2"><div><label>Default username</label><input name="user" placeholder="if the source has none"></div>'
            '<div><label>Type</label><select name="auth"><option value="key">Private key</option>'
            '<option value="password">Password</option></select></div></div>'
            '<label>Private key or password</label><textarea name="secret" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----  …"></textarea>'
            f'<label>Grant access (terminal and SFTP) to the team</label><select name="team">{topts}</select>'
            '<p><button class="primary">Import</button></p></form>')
    return layout(req, "Import hosts", body, "hosts")


# --- audit ----------------------------------------------------------------------
def audit_table(rows):
    if not rows:
        return '<p class="muted">No events.</p>'
    return ('<table><tr><th>Date</th><th>Who</th><th>Action</th><th>Detail</th><th>IP</th></tr>' + "".join(
        f'<tr><td>{fmt_ts(r["ts"])}</td><td>{e(r["actor"])}</td><td class="mono">{e(r["action"])}</td>'
        f'<td>{e(r["detail"])}</td><td class="mono muted">{e(r["ip"])}</td></tr>' for r in rows) + "</table>")


async def audit(req):
    rows = req.app["store"].q("SELECT * FROM audit ORDER BY ts DESC LIMIT 500")
    return layout(req, "Audit", '<h1>Audit</h1><p class="sub">Last 500 events (logins, access, '
                  'administration changes).</p>' + audit_table(rows), "audit")


# --- API for the app -----------------------------------------------------------------
def _bearer(req):
    h = req.headers.get("Authorization", "")
    return h[7:] if h.startswith("Bearer ") else ""


def _server_meta(req):
    return {"version": req.app["version"], "api": API_VERSION, "min_client": MIN_CLIENT,
            "download_url": req.app["cfg"].public_url.rstrip("/") + "/download"}


async def api_info(req):
    cfg = req.app["cfg"]
    return web.json_response({"name": cfg.org_name, "ssh_host": cfg.public_host, "ssh_port": cfg.public_ssh_port,
                              "fingerprint": req.app["fingerprint"], **_server_meta(req)})


def _client_too_old(client):
    """The app sends "Nexo/2.11.0 (linux)". Older ones sent just "Nexo": those are accepted, because
    every app that can connect to an organization already meets the current minimum."""
    m = re.match(r"Nexo/(\d+(?:\.\d+)*)", client or "")
    return bool(m) and ver_tuple(m.group(1)) < ver_tuple(MIN_CLIENT)


async def api_login(req):
    store, cfg = req.app["store"], req.app["cfg"]
    ip = client_ip(req)
    if too_many_fails(ip):
        return web.json_response({"error": "Too many attempts. Wait a few minutes."}, status=429)
    try:
        data = await req.json()
    except Exception:  # noqa: BLE001
        return web.json_response({"error": exact("Invalid JSON")}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"error": exact("Invalid JSON")}, status=400)
    client = str(data.get("client", "app"))[:80]
    if _client_too_old(client):
        return web.json_response({"error": _("Your Nexo version is too old for this server (minimum {v}). Update it from {url}",
                                             v=MIN_CLIENT, url=cfg.public_url.rstrip("/") + "/download"),
                                  "code": "client_too_old", **_server_meta(req)}, status=426)
    u, err = store.check_login(data.get("username", ""), data.get("password", ""), data.get("totp", ""))
    if u is None:
        WEB_FAILS.setdefault(ip, []).append(time.time())
        store.audit(str(data.get("username", ""))[:60], "app.login_failed", err, ip)
        return web.json_response({"error": exact(err)}, status=401)
    if not u["totp_enabled"]:
        return web.json_response({"error": _("First enable your 2FA by signing in at {url}", url=cfg.public_url)}, status=403)
    if u["must_change_pw"]:
        return web.json_response({"error": _("You must change your temporary password at {url}", url=cfg.public_url)}, status=403)
    tok, _x = store.issue_token(u["id"], "app", cfg.token_hours, client)
    store.audit(u["username"], "app.login", client, ip)
    return web.json_response({"token": tok, "expires": time.time() + cfg.token_hours * 3600,
                              "username": u["username"], "name": cfg.org_name, "ssh_host": cfg.public_host,
                              "ssh_port": cfg.public_ssh_port, "fingerprint": req.app["fingerprint"],
                              **_server_meta(req)})


async def api_hosts(req):
    store = req.app["store"]
    u, _x = store.token_user(_bearer(req), "app")
    if u is None:
        return web.json_response({"error": exact("Session expired or revoked")}, status=401)
    return web.json_response({"username": u["username"], "hosts": store.allowed_hosts(u["id"])})


async def api_logout(req):
    req.app["store"].revoke_token(_bearer(req))
    return web.json_response({"ok": True})


async def download_redirect(req):
    """/descargar was the download page up to 1.1.1; invitations already sent still link to it."""
    raise web.HTTPMovedPermanently("/download")


async def healthz(req):
    return web.Response(text="ok")


@web.middleware
async def security_headers(req, handler):
    resp = await handler(req)
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Content-Security-Policy",
                            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                            "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; frame-ancestors 'none'")
    return resp


def make_app(store, cfg, fingerprint, version):
    app = web.Application(middlewares=[lang_mw, security_headers, auth_mw], client_max_size=2 * 1024 * 1024)
    app["store"], app["cfg"], app["fingerprint"], app["version"] = store, cfg, fingerprint, version
    r = app.router
    r.add_get("/login", login_get)
    r.add_post("/login", login_post)
    r.add_route("*", "/setup-2fa", setup_2fa)
    r.add_post("/logout", logout)
    r.add_route("*", "/password", password_page)
    r.add_get("/", home)
    r.add_get("/me", me)
    r.add_get("/sessions", sessions)
    r.add_post("/sessions/{sid}/kill", session_kill)
    r.add_get("/sessions/{sid}/play", session_play)
    r.add_get("/sessions/{sid}/cast", session_cast)
    r.add_get("/users", users)
    r.add_post("/users/new", user_new)
    r.add_post("/users/{uid:\\d+}/toggle", user_toggle)
    r.add_route("*", "/users/{uid:\\d+}", user_edit)
    r.add_route("*", "/teams", teams)
    r.add_get("/hosts", hosts)
    r.add_route("*", "/hosts/new", host_new)
    r.add_route("*", "/hosts/import", host_import)
    r.add_get("/download", download_page)
    r.add_get("/descargar", download_redirect)
    r.add_route("*", "/hosts/{hid:\\d+}", host_edit)
    r.add_get("/audit", audit)
    r.add_get("/api/v1/info", api_info)
    r.add_post("/api/v1/login", api_login)
    r.add_get("/api/v1/hosts", api_hosts)
    r.add_post("/api/v1/logout", api_logout)
    r.add_get("/healthz", healthz)
    r.add_static("/static/", STATIC)
    return app
