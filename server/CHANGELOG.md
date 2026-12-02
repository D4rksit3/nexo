# Nexo Server: changelog

Server releases are published as an image at `ghcr.io/d4rksit3/nexo-server` from the
`server-vX.Y.Z` tags.

## 1.1.3 (2026-12-02)

- Fix: session recordings did not play in the panel (the player stayed on an error icon). The page's
  security policy blocked the WebAssembly the player needs; it now allows `'wasm-unsafe-eval'`
  (WebAssembly only, not `eval`)

## 1.1.2 (2026-12-01)

- Code, logs, comments, docs and messages are now in **English**. The panel is written in English
  and translated to Spanish (`i18n.py`); English is the default when the browser does not ask for
  Spanish. The app API keeps answering in Spanish unless the request sends `Accept-Language: en`
- The download page moved to `/download`; `/descargar` redirects there, so invitations already sent
  keep working
- Audit codes are now English (`admin.create_user`, `ssh.login_failed`…). Existing entries are
  renamed on startup
- Messages shown to `ssh` clients are English first, then Spanish
- Fix: deleting a host from the panel answered with an internal error (500)
- Fix: the Spanish-only messages of the import reader now show in English in the English panel
- `docker-compose.yml`: the volume has a fixed name (`nexo-data`), so the backup command in the README
  finds it; documents `NEXO_ADMIN_PASSWORD`

## 1.1.1 (2026-11-30)

- Panel in **English and Spanish**: picked from the browser language, and switchable with the
  ES · EN selector (kept in a cookie). The invitation for new users comes out in the panel language
- The SSH gateway messages that `ssh` clients see (password, 2FA, permissions) are in both languages

## 1.1.0 (2026-11-30)

- Image published on GHCR for amd64 and arm64. Runs with any uid (for example 568, the TrueNAS one)
- Lightweight health check: `python -m nexo_server.health`
- Master key through `NEXO_MASTER_KEY` or `NEXO_MASTER_KEY_FILE`, with `python -m nexo_server gen-key`.
  If the key does not decrypt the stored credentials, the server stops with a warning
- `NEXO_RECORD_DAYS`: deletes recordings older than N days
- Public `/descargar` page with the Nexo app for Ubuntu (Snap Store, .deb) and Windows (Microsoft Store,
  installer), and an invitation ready to copy when a user is created
- **Hosts → Import** from MobaXterm, mRemoteNG, PuTTY, KiTTY and Remmina, with an optional shared
  credential and access for a team
- API: `/api/v1/info` reports `api` and `min_client`; apps that are too old get a 426 with the
  download link
- Security: the temporary password no longer travels in the URL; behind a proxy the last
  `X-Forwarded-For` address is used; removing an access, deleting a host or a team cuts the affected
  connections, and every new channel checks the permission again; the SSH gateway rejects users who
  have not changed their temporary password
- Dependencies: asyncssh 2.24.2, aiohttp 3.14.5, cryptography 50.0.2

## 1.0.0 (2026-11-25)

- First release: SSH gateway (terminal, commands, SFTP and `-L`/`-D` tunnels) with encrypted
  credentials that never reach the user, web panel with mandatory 2FA, users, teams, per-host
  permissions, instant blocking, session recording and audit log
