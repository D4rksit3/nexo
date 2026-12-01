"""Nexo Server entry point and admin commands.

  python -m nexo_server                 start the SSH gateway and the web panel
  python -m nexo_server create-admin U  create an administrator (prints its temporary password)
  python -m nexo_server reset-2fa U     reset a user's 2FA
  python -m nexo_server unblock U       unblock a user
  python -m nexo_server gen-key         generate a master key for NEXO_MASTER_KEY
  python -m nexo_server.health          check that the panel answers (used by Docker; lightweight)
"""
import asyncio
import base64
import logging
import secrets
import os
import signal
import sys

import asyncssh
from aiohttp import web

from . import __version__, gateway
from .config import Config
from .store import Store
from .web import make_app, temp_password

log = logging.getLogger("nexo")


def bootstrap_admin(store):
    if store.one("SELECT COUNT(*) c FROM users")["c"]:
        return
    name = os.environ.get("NEXO_ADMIN_USER", "admin")
    pw = os.environ.get("NEXO_ADMIN_PASSWORD") or temp_password()
    store.create_user(name, pw, "admin", "Administrator", must_change=True)
    store.audit("system", "bootstrap.admin", name)
    bar = "=" * 64
    print(f"\n{bar}\n  Nexo Server: first administrator created\n  username: {name}\n"
          f"  password: {pw}   (temporary; you will be asked to change it and enable 2FA)\n{bar}\n", flush=True)


async def serve(cfg, store):
    gw = await gateway.start(store, cfg)
    fp = asyncssh.read_private_key(os.path.join(store.data_dir, "ssh_host_ed25519_key")).get_fingerprint()
    app = make_app(store, cfg, fp, __version__)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, cfg.http_bind, cfg.http_port)
    await site.start()
    log.info("Web panel at %s (listening on %s:%s)", cfg.public_url, cfg.http_bind, cfg.http_port)
    # on startup, sessions left open by a restart are marked as ended
    store.run("UPDATE sessions SET ended = started WHERE ended IS NULL")
    purge = asyncio.ensure_future(_purge_loop(store, cfg.record_days)) if cfg.record_days > 0 else None
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for s in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(s, stop.set)
        except NotImplementedError:
            pass
    await stop.wait()
    if purge:
        purge.cancel()
    gw.close()
    await runner.cleanup()


async def _purge_loop(store, days):
    while True:
        n = store.purge_recordings(days)
        if n:
            log.info("Recordings older than %s days deleted: %s", days, n)
            store.audit("system", "recordings.purge", f"{n} deleted (older than {days} days)")
        await asyncio.sleep(6 * 3600)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    # With a uid that has no /etc/passwd entry (TrueNAS uses 568, Kubernetes a random one) asyncssh
    # cannot work out the local user name and fails to connect to the hosts: give it one.
    for var in ("USER", "LOGNAME"):
        os.environ.setdefault(var, "nexo")
    if argv and argv[0] == "healthcheck":
        from .health import main as health
        health()
    if argv and argv[0] == "gen-key":
        print(base64.b64encode(secrets.token_bytes(32)).decode())
        return
    os.umask(0o077)
    logging.basicConfig(level=os.environ.get("NEXO_LOG", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("asyncssh").setLevel(logging.WARNING)
    cfg = Config()
    store = Store(cfg.data_dir)
    if argv and argv[0] in ("create-admin", "reset-2fa", "unblock"):
        if len(argv) < 2:
            sys.exit(f"Usage: python -m nexo_server {argv[0]} <username>")
        name = argv[1]
        u = store.user_by_name(name)
        if argv[0] == "create-admin":
            if u:
                sys.exit("That user already exists")
            pw = temp_password()
            store.create_user(name, pw, "admin", must_change=True)
            store.audit("console", "admin.create_user", name)
            print(f"Administrator {name} created. Temporary password: {pw}")
        elif u is None:
            sys.exit("No such user")
        elif argv[0] == "reset-2fa":
            store.run("UPDATE users SET totp_enabled = 0, totp_secret = NULL, totp_last_step = 0 WHERE id = ?", u["id"])
            store.revoke_user_tokens(u["id"])
            store.audit("console", "admin.reset_2fa", name)
            print(f"2FA of {name} reset")
        else:
            store.run("UPDATE users SET disabled = 0 WHERE id = ?", u["id"])
            store.audit("console", "admin.unblock", name)
            print(f"{name} unblocked")
        return
    if not store.check_key():
        sys.exit("The master key does not decrypt the stored credentials. Did NEXO_MASTER_KEY change? "
                 "Use the same key the hosts were added with.")
    if not store.key_external:
        log.warning("The master key is in %s/master.key, next to the database. A backup of that folder is "
                    "enough to decrypt the credentials: consider passing it in NEXO_MASTER_KEY.", cfg.data_dir)
    bootstrap_admin(store)
    log.info("Nexo Server %s · organization: %s · data in %s", __version__, cfg.org_name, cfg.data_dir)
    asyncio.run(serve(cfg, store))


if __name__ == "__main__":
    main()
