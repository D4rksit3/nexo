<p align="center">
  <img src="nexo/nexo.svg" width="96" alt="Nexo">
</p>

<h1 align="center">Nexo</h1>

**English** · [Español](README.es.md)

<p align="center">
  <b>SSH · SFTP · tunnels · RDP · database client</b> with an encrypted vault, plus <b>Nexo Server</b>: a self-hosted
  access server that lets your organization control who can reach which server <b>without handing out keys</b>.
</p>

<p align="center">
  <a href="https://snapcraft.io/nexo">
    <img alt="Get it from the Snap Store" src="https://snapcraft.io/static/images/badges/en/snap-store-black.svg" height="56">
  </a>
  &nbsp;
  <a href="https://apps.microsoft.com/detail/9pdvlkh7q281?mode=direct">
    <img alt="Get it from Microsoft Store" src="https://get.microsoft.com/images/en-us%20dark.svg" height="56">
  </a>
  &nbsp;
  <a href="https://apps.truenas.com/catalog/nexo-server_community/">
    <img alt="Nexo Server on TrueNAS Apps" src="docs/img/badges/truenas-catalog-en.svg" height="56">
  </a>
</p>

<p align="center">
  <img src="docs/img/nexo-todo-en-uno.png" alt="Nexo: every feature in one picture" width="960">
</p>

---

## Contents

1. [What is Nexo](#1-what-is-nexo)
2. [Screenshots](#2-screenshots)
3. [Installing the desktop app (step by step)](#3-installing-the-desktop-app-step-by-step)
4. [Deploying Nexo Server for your organization (step by step)](#4-deploying-nexo-server-for-your-organization-step-by-step)
5. [How users connect](#5-how-users-connect)
6. [Day-to-day operations: blocking, auditing, recordings](#6-day-to-day-operations-blocking-auditing-recordings)
7. [Backups and upgrades](#7-backups-and-upgrades)
8. [Reference: environment variables and ports](#8-reference-environment-variables-and-ports)
9. [Security model](#9-security-model)
10. [Known limitations](#10-known-limitations)
11. [License](#11-license)

---

## 1. What is Nexo

Nexo has two parts that you can use together or on their own:

| Part | Who it's for | What it does |
|---|---|---|
| **Nexo app** (desktop, Linux) | Anyone who manages servers | Hosts, keys, split-screen terminal, SFTP, tunnels and RDP. Everything is stored in an encrypted local vault. |
| **Nexo Server** (Docker) | Organizations | Stores server credentials and grants access per person or per team, with 2FA, instant blocking, session recording and auditing. |

```
  Nexo app / ssh (each person)         Nexo Server (Docker)                         Your servers
  ─────────────────────────────        ─────────────────────────────────            ──────────────
  user + password + 2FA          ──▶   API: validates and issues a short-lived token
  terminal / sftp / tunnel       ──▶   SSH gateway :2222 ── opens the session  ──▶  web-01
                                         · checks permissions  with credentials     db-01
                                         · records the session that never leave     erp-prod
                                                               the server
  Administrator (browser)        ──▶   Web panel: users, hosts, permissions, blocking,
                                         live sessions, recordings and audit log
```

**Key features**

- 🔐 **Encrypted vault** (AES-256-GCM + scrypt) with a master password and auto-lock.
- 🖥️ **Terminal** with tabs and **split screen**: drag a tab onto the edge of another terminal to place
  it alongside.
- 📁 **Dual-pane SFTP**: your files on the left, the server's on the right. Drag from one side to the
  other, or use **Upload →** / **← Download**; it asks before overwriting and transfers can be cancelled.
  Remote files open in your editor and are uploaded automatically when you save.
- 🔀 **Tunnels**: local, remote and SOCKS; **jump hosts** (bastions) with key or password.
- 🪟 **RDP** inside the app, in a tab, with no external programs (engine: [aardwolf](https://github.com/skelsec/aardwolf), MIT). NLA, text clipboard, full screen and Ctrl+Alt+Del. It resizes automatically to fit the window. Optional per-host **Remote Credential Guard** (you sign in with Kerberos and your password never reaches the server), on both Windows and Linux, without FreeRDP.
- 🗄️ **Databases**: PostgreSQL, MySQL/MariaDB, SQL Server, MongoDB and Redis, with an object tree, a
  syntax-highlighted editor, tabular results, CSV export, **read-only** mode and an **automatic SSH
  tunnel**.
- 🔑 **SSH keys**: generate or import them; they are loaded into Nexo's own agent and are never written
  to disk unencrypted.
- 🏢 **Organizations**: connect to a Nexo Server and see only what has been assigned to you.
- 📁 **Nested groups**: subfolders inside each group, which you can move by dragging their header.
- 📥 **Import your connections** from MobaXterm, mRemoteNG (including passwords), PuTTY/KiTTY, Remmina,
  `.rdp` files and `~/.ssh/config`. **Export** them to an encrypted `.nexo` file to take them to another machine.
- ⌨️ Command palette (`Ctrl+K`), groups with icons, 14 themes and accent colors. `Ctrl+D` closes the tab, as in any terminal.

---

## 2. Screenshots

### Desktop app

| Home and recent hosts | Command palette (`Ctrl+K`) |
|---|---|
| ![Home](docs/img/app-02-inicio.png) | ![Palette](docs/img/app-04-paleta.png) |

| Themes and accent colors | Organizations (Nexo Server) |
|---|---|
| ![Themes](docs/img/app-05-temas.png) | ![Organizations](docs/img/app-06-organizaciones.png) |

| Database (PostgreSQL) | Database (MongoDB) |
|---|---|
| ![PostgreSQL](docs/img/app-08-postgres.png) | ![MongoDB](docs/img/app-09-mongodb.png) |

### Nexo Server web panel

| Overview | Users (block with one click) |
|---|---|
| ![Overview](docs/img/web-03-resumen.png) | ![Users](docs/img/web-04-usuarios.png) |

| Per-host permissions | Session recording playback |
|---|---|
| ![Permissions](docs/img/web-05-host-permisos.png) | ![Recording](docs/img/web-07-grabacion.png) |

---

## 3. Installing the desktop app (step by step)

> Tested on **Ubuntu 24.04 / 26.04**. Works on distributions with GTK 3 and VTE.
> On **Windows 10 (21H2+) / 11** it is installed with a setup wizard that runs it on WSL2 (option C).
>
> The desktop app's interface is currently in Spanish. Menu and button names below are given in English,
> with the on-screen Spanish label in parentheses where it helps you find them.

### Step 1 — Download and install

**Option A: prebuilt package (recommended)**

1. Go to **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** and download `nexo_<version>_amd64.deb`.
2. Install it (apt pulls in the dependencies automatically):

   ```bash
   sudo apt install ./nexo_*_amd64.deb
   ```

**Option A2: Fedora (`.rpm`)**

From **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** download `nexo-<version>-1.fc<N>.x86_64.rpm`
and install it (dnf pulls in the dependencies, including FreeRDP and sshpass):

```bash
sudo dnf install ./nexo-*.x86_64.rpm
```

The package is built for one Fedora release (currently Fedora 45; the `fc<N>` in the name), because the
RDP engine is compiled for that release's Python. To build it for another one:
`FEDORA=44 ./packaging/build-rpm.sh` (needs Docker).

**Option B: build the package from source**

```bash
git clone https://github.com/D4rksit3/nexo.git
cd nexo
./packaging/build-deb.sh            # creates dist/nexo_<version>_<arch>.deb (downloads aardwolf with pip)
sudo apt install ./dist/nexo_*_amd64.deb
```

**Option B2: Snap (Ubuntu App Center)**

<a href="https://snapcraft.io/nexo">
  <img alt="Get it from the Snap Store" src="https://snapcraft.io/static/images/badges/en/snap-store-black.svg">
</a>

```bash
sudo snap install nexo
```

You can also find it by searching for "Nexo" in the **App Center**. The snap bundles everything: ssh,
sshpass, the RDP engine, the database drivers and the fonts. It updates itself. Differences from the `.deb`:

- It runs sandboxed and cannot see your hidden folders. "Import `~/.ssh/config`" (*Importar `~/.ssh/config`*) and "Import key" (*Importar llave*) open a
  file chooser so you can pick the file (press `Ctrl+H` to show hidden folders).
- Its vault is separate from the `.deb` one (`~/snap/nexo/`). If you switch from one to the other,
  import your hosts again.
- The **local terminal** is sandboxed too. To manage your own machine, use your system terminal.

To build the snap from source: `snapcraft pack` (requires `snapcraft` and LXD).

**Option C: Windows 10 (21H2 or later) / 11**

Nexo relies on Linux components (the VTE terminal, `sshpass`, `ssh-agent`), so on Windows it runs
inside **WSL2**. Thanks to WSLg, its windows look like those of any other Windows program.
The installer sets everything up:

1. From **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** download `NexoSetup-<version>.exe`.
2. Run it. Windows may show *"Windows protected your PC"* because the installer is not signed:
   click **More info → Run anyway**.
3. The wizard:
   - enables **WSL** if you don't have it. This requires administrator rights and a **reboot**; once you
     sign back in, the installation resumes on its own;
   - downloads the **official Ubuntu 24.04 for WSL** image (about 350 MB, first time only) and verifies
     its **SHA256**;
   - creates a dedicated WSL distribution called **"Nexo"**, without touching any others you may have,
     and installs the app inside it.
4. Open **Nexo** from the Start menu.

- **Update:** run the `NexoSetup` of the new version; your vault is kept.
- **Uninstall:** *Settings → Apps → Nexo*. Before removing anything, it saves a copy of the vault
  (still encrypted) to `Documentos\Nexo-respaldo-<fecha>.tar.gz` (in your Documents folder).
- **Without the installer:** `nexo-windows-<version>.zip` contains the same thing; unzip it and run
  `Instalar-Nexo.cmd`.
- **Where your data lives:** `\\wsl$\Nexo\home\nexo\.local\share\nexo`. Installation log:
  `%LOCALAPPDATA%\Nexo\instalacion.log`.

To build the Windows packages from Linux: `./packaging/build-windows.sh` (requires Docker).

On Linux, recommended for full functionality: `sudo apt install sshpass`. It is used for password
logins and organizations. RDP is already built into Nexo.

### Step 2 — Open Nexo and create your vault

Open **Nexo** from the applications menu or type `nexo` in a terminal. On first launch it asks you to
create a **master password**: it encrypts everything you store and **cannot be recovered** if you forget it.

<img src="docs/img/app-01-bloqueo.png" alt="Create vault" width="720">

### Step 3 — Add your servers

- **One at a time:** the **+** button in the *Hosts* panel. Choose the protocol (SSH or RDP), address,
  user, key or password, group and icon.
- **All at once:** settings menu → **Import connections…** (*Importar conexiones…*). It brings in your hosts from MobaXterm
  (`.mxtsessions`), mRemoteNG (`confCons.xml`), PuTTY/KiTTY, Remmina, `.rdp` files, `~/.ssh/config`
  (with its keys) or a `.nexo` file. They are placed in a folder named after the source app, keeping their subfolders.
- **Move them to another machine:** settings menu → **Export connections…** (*Exportar conexiones…*) saves everything (or a single
  folder) to a `.nexo` file, encrypted with a password of your choice. It can be opened in Nexo on Linux or Windows.

<img src="docs/img/app-07-nuevo-host.png" alt="New host" width="720">

### Step 4 — Connect

- **Double-click** a host, or press **`Ctrl+K`** and type its name.
- **Split the screen:** drag a tab to the left, right, top or bottom edge of the terminal. You can also
  use `Ctrl+Shift+E` (right) or `Ctrl+Shift+O` (below).
- **SFTP:** the folder button on each host, or in the toolbar of an open SSH terminal. It opens in two
  panes: **This computer** (*Este equipo*, left) and the server (right).
  - Drag files or folders from one pane to the other; drop them on a folder to put them inside it.
  - **Upload →** (*Subir →*, `Ctrl+→`) and **← Download** (*← Bajar*, `Ctrl+←`) copy the selection to the folder open on the other side.
  - If something already exists, choose **Replace** (*Reemplazar*) or **Skip existing** (*Omitir existentes*). Cancelled or interrupted
    transfers never leave half-written files: data is transferred under a temporary name and renamed when done.
  - In **This computer**, deleting sends files to the **trash**; `Ctrl+H` shows hidden files.
  - Server files you open are uploaded automatically when you save them.
- **Hide the side panel** and show only the console: `F9`.

### Step 5 — Databases

1. **+** button → under **Protocol** (*Protocolo*) choose the engine: PostgreSQL, MySQL/MariaDB, SQL Server, MongoDB or Redis.
   The port is filled in automatically.
2. Enter the address, user and password. On the **Database** tab (*Base de datos*), set the initial database and,
   optionally, enable:
   - **Read-only** (*Solo lectura*): recommended for production. Blocks `INSERT`, `UPDATE`, `DELETE`, `$out`, `SET`
     and other writes.
   - **TLS/SSL:** if the server requires it.
   - **Authentication database** (*Base de autenticación*, MongoDB only): usually `admin`.
3. If the database is **not reachable** from your network, pick an SSH host that can reach it under
   **"Jump via"** (*Saltar por*). Nexo opens a tunnel automatically when you connect and closes it when you leave. It can
   be a host from your organization that has tunnel permission.
4. Double-click: databases, schemas, tables, collections or keys appear on the left. Double-click a
   table to see its rows; **`Ctrl+Enter`** runs the query (or whatever you have selected).

| Engine | What you type in the editor |
|---|---|
| PostgreSQL / MySQL / SQL Server | Plain SQL; multiple statements separated by `;` |
| MongoDB | A JSON filter for the selected collection, or `coleccion.find({...})`, `coleccion.count({...})`, `coleccion.aggregate([...])` (where `coleccion` is your collection name) |
| Redis | One command per line: `GET clave`, `HGETALL usuario:1`, `SCAN 0 MATCH sesion:*` |

The drivers are installed with the package (as recommended dependencies). If one is missing, the app
tells you which: `sudo apt install python3-psycopg2 python3-pymysql python3-pymssql python3-pymongo python3-redis`.

### Updates

On startup, and every 12 hours after that, Nexo checks GitHub for a new version. If there is one, an
**"Update x.y.z"** (*Actualización x.y.z*) button appears in the top bar. The notice explains what changed and how to update,
depending on how you installed it:

- **Snap:** close Nexo and open it again, or run `sudo snap refresh nexo`.
- **`.deb`:** shows the command to copy and paste.
- **`.rpm`:** shows the `sudo dnf install …` command with the new package.
- **Windows:** links to the new installer.

**"Versions" panel** (*Versiones*; the rocket at the bottom of the sidebar; it lights up when there is something new):
lists every version published on GitHub with its date and release notes, and marks the one you have installed.

- **Newer:** an **Update** (*Actualizar*) button with the command for your install type.
- **Older:** **Go back to this one** (*Volver a esta*), in case a version gives you trouble (on `.deb` this uses
  `--allow-downgrades`; on snap, `sudo snap revert nexo`).
- If you installed from GitHub, each version has a **direct download** (`.deb`, `.rpm`, or `.exe`/`.zip` on Windows).

The check is an anonymous request to GitHub's public API; it sends nothing from your vault or your
machine. It can be turned off in **Settings → Notify me about updates** (*Ajustes → Avisarme de actualizaciones*), and
**Settings → Check for updates** (*Ajustes → Buscar actualizaciones*) runs it manually.

---

## 4. Deploying Nexo Server for your organization (step by step)

Nexo Server is a single Docker container. It exposes two ports and keeps all of its state in one volume:

| What | Where |
|---|---|
| Web panel and API (HTTP) | port `8080` — publish it behind an HTTPS reverse proxy |
| SSH gateway (used by the Nexo app and by any `ssh`/`sftp` client) | port `2222` — exposed directly, no HTTP proxy |
| Persistent data (database, gateway host key, recordings) | volume mounted at `/data` |
| Master key that encrypts host credentials | `NEXO_MASTER_KEY` environment variable (or `NEXO_MASTER_KEY_FILE`) |

### Step 1 — Requirements

- A Linux server with **Docker** and **Docker Compose**. 1 vCPU and 1 GB of RAM are enough.
- That server must have **network access** (directly or over VPN) to the hosts you are going to manage.
- A **domain name** and a reverse proxy with **HTTPS** for the panel: Nginx, Nginx Proxy Manager, Traefik or Caddy.

### Step 2 — Download the docker-compose file

The image is published at `ghcr.io/d4rksit3/nexo-server` (amd64 and arm64), so there is nothing to
build:

```bash
mkdir nexo-server && cd nexo-server
curl -fsSLO https://raw.githubusercontent.com/D4rksit3/nexo/main/server/docker-compose.yml
```

> **TrueNAS SCALE:** Nexo Server is in the official community catalog. Go to *Apps → Discover Apps*,
> search for **Nexo Server** and install it ([catalog page](https://apps.truenas.com/catalog/nexo-server_community/)). You do not need this
> compose file there.
>
> <a href="https://apps.truenas.com/catalog/nexo-server_community/"><img alt="Nexo Server on TrueNAS Apps" src="docs/img/badges/truenas-catalog-en.svg" height="44"></a>
>
> To run it as a custom app instead, use *Custom App → Install via YAML*, paste that same file and replace
> the named volume with a dataset (`/mnt/<pool>/apps/nexo-server:/data`). It works with TrueNAS's `568`
> user: the container only needs write access to `/data`.

### Step 3 — Configure

First, generate the **master key**, which encrypts your servers' credentials:

```bash
docker run --rm ghcr.io/d4rksit3/nexo-server:1.1.3 python -m nexo_server gen-key
```

Store it in your password manager, **off** the server: without it the credentials cannot be
recovered, and if it ends up in the same backup as the database, anyone holding that backup can decrypt them.

Then edit `docker-compose.yml` and change at least these variables:

```yaml
    environment:
      NEXO_ORG_NAME: "Acme Corp"                     # name shown to users
      NEXO_PUBLIC_HOST: "nexo.acme.com"              # hostname users connect to over SSH
      NEXO_PUBLIC_URL: "https://nexo.acme.com"       # panel address (with HTTPS)
      NEXO_TRUST_PROXY: "1"                          # if it runs behind a reverse proxy
      NEXO_MASTER_KEY: "la-llave-de-gen-key"         # the key printed by gen-key
```

With Docker Swarm or *secrets* you can use `NEXO_MASTER_KEY_FILE=/run/secrets/nexo_key` instead.

All options are listed in the [reference](#8-reference-environment-variables-and-ports).

### Step 4 — Start the server

```bash
docker compose up -d
docker compose logs nexo
```

The log shows the **temporary password for the first administrator**:

```
================================================================
  Nexo Server: first administrator created
  username: admin
  password: Xk3...   (temporary; you will be asked to change it and enable 2FA)
================================================================
```

Check that it is healthy with `docker compose ps`, which should show `healthy`.

### Step 5 — Publish the panel over HTTPS

The panel listens on port `8080` of the server. Publish it through your reverse proxy, for example with **Nginx**:

```nginx
server {
    listen 443 ssl http2;
    server_name nexo.acme.com;
    ssl_certificate     /etc/letsencrypt/live/nexo.acme.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/nexo.acme.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
}
```

With **Nginx Proxy Manager**:
1. *Proxy Hosts* → *Add Proxy Host*: domain `nexo.acme.com`, forward to `http://<server-IP>:8080`.
2. *SSL* tab: request a Let's Encrypt certificate and enable *Force SSL*.

**Port `2222`** (the SSH gateway) is exposed directly, not through the HTTP proxy. Open it only to the
people who need to connect, ideally over VPN or with an IP allowlist on your firewall.

### Step 6 — First administrator login

The panel is available in **English and Spanish**: it follows the browser language and can be switched
with the **ES · EN** selector.

1. Open `https://nexo.acme.com` and sign in as `admin` with the temporary password.

   <img src="docs/img/web-01-login.png" alt="Sign in" width="640">

2. **Enable 2FA**, which is mandatory: scan the code with Google Authenticator, Microsoft
   Authenticator or a similar app, and enter the 6 digits.

   <img src="docs/img/web-02-2fa.png" alt="Enable 2FA" width="640">

3. Replace the temporary password with your own.

### Step 7 — Add your servers

**Hosts → + New host**:
- **Name:** what users will see (`erp-prod`).
- **Address and port:** how Nexo Server reaches that host.
- **User on the server:** the account the gateway will log in as (`deploy`, `ubuntu`…).
- **Credential:** the private key (without a passphrase) or the password. It is stored **encrypted** and
  **never shown again**.
- **Record sessions:** yes or no.

The first connection pins the server's host key fingerprint. If it changes later, Nexo refuses to connect
until an administrator reviews it.

**Already have them in another app?** **Hosts → Import** brings in SSH connections from **MobaXterm**
(`.mxtsessions` / `MobaXterm.ini`), **mRemoteNG** (`confCons.xml`, including passwords), **PuTTY** and
**KiTTY** (`.reg`) and **Remmina**. They land in a group named after that app, keeping its folder tree.
Since MobaXterm and PuTTY don't export passwords or keys, you can provide a **shared credential** that is
applied to any connection that doesn't bring its own, and grant a team access in the same step. Duplicates
are skipped, and RDP or VNC connections are reported but not imported, because the gateway only handles SSH.

### Step 8 — Create users and teams

- **Users → New user:** generates a temporary password and a **ready-to-copy invitation** with the links
  to install the app (Snap Store and Microsoft Store), the panel address and the steps to follow. The
  password is shown **only once** and is not stored anywhere: send it over a private channel. On their
  first login to the panel, the person changes it and enables 2FA.
- **Teams:** group people (Support, Development, Vendor X…) to grant permissions in bulk. Members are
  assigned when editing each user.

<img src="docs/img/web-04-usuarios.png" alt="Users" width="760">

### Step 9 — Grant access

On each host's page, use **"Grant access to"** to pick a person or a team and tick the permissions:

| Permission | Allows |
|---|---|
| **Terminal** | Interactive session and commands (recorded) |
| **SFTP** | File transfers |
| **Tunnels** | `-L` / `-D` forwarding, for example to a database or an internal web panel |

<img src="docs/img/web-05-host-permisos.png" alt="Per-host permissions" width="760">

---

## 5. How users connect

### With the Nexo app (recommended)

Each person needs the app, which is free: on **Ubuntu** from the Snap Store
(`sudo snap install nexo`) or the `.deb`, and on **Windows 10/11** from the Microsoft Store or the
installer. The panel has a public page, `https://nexo.acme.com/download`, that shows the option for the
visitor's operating system first, followed by the next steps.

1. In the app, click the **building** icon in the left sidebar → **+ (Connect to an organization)** (*Conectar a una organización*).
2. Enter the panel URL (`https://nexo.acme.com`), your username, your password and your 2FA code.
3. The hosts assigned to you appear in their own group. Double-click to connect; you can also open
   SFTP and split the screen just like with any other host.

<img src="docs/img/app-06-organizaciones.png" alt="Organizations in the app" width="760">

An app session lasts `NEXO_TOKEN_HOURS` hours (12 by default). After that it asks for 2FA again.

If someone uses a version of the app that is too old for the server, the login responds with the
download link instead of failing without explanation.

### With any SSH client

```bash
ssh  -p 2222 alice:erp-prod@nexo.acme.com                    # asks for password + 2FA code
sftp -P 2222 alice:erp-prod@nexo.acme.com
ssh  -p 2222 -L 5433:127.0.0.1:5432 alice:pg-main@nexo.acme.com   # tunnel (if permitted)
```

The login format is `<nexo-user>:<host-name>@<NEXO_PUBLIC_HOST>` (`alice` above stands for your Nexo
username). Each user sees their exact commands on the **My access** page of the panel.

---

## 6. Day-to-day operations: blocking, auditing, recordings

- **Block someone:** *Users* → **Block**. Their open sessions are cut off **immediately** and their
  tokens are revoked. There is no need to touch keys on any server.
- **Remove a single access grant:** on the host's page → **Remove**.
- **Sessions:** who is connected right now, from which IP and how much traffic they moved. From there
  you can **terminate** a session.
- **Recordings:** the **View recording** button replays the terminal exactly as the user saw it, or
  downloads it in `.cast` format.
- **Audit log:** logins, failed attempts, denied access and every administrative change.

| Sessions | Recording |
|---|---|
| ![Sessions](docs/img/web-06-sesiones.png) | ![Recording](docs/img/web-07-grabacion.png) |

**Command-line administration** (for example, if an administrator lost their phone):

```bash
docker compose exec nexo python -m nexo_server create-admin second_admin
docker compose exec nexo python -m nexo_server reset-2fa alice
docker compose exec nexo python -m nexo_server unblock alice
```

(`second_admin` is the name of the new administrator and `alice` is the user to act on.)

---

## 7. Backups and upgrades

All state lives in the `nexo-data` volume (`/data` inside the container):

| File | Contents |
|---|---|
| `nexo.db` | Users, teams, hosts, permissions, sessions and audit log |
| `master.key` | Only if you did not set `NEXO_MASTER_KEY`: the key that encrypts the credentials. **Without it they cannot be recovered.** |
| `ssh_host_ed25519_key` | The SSH gateway's identity. If it changes, clients see a warning. |
| `recordings/` | `.cast` recordings |

**Backup:**

```bash
docker run --rm -v nexo-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/nexo-$(date +%F).tar.gz -C /data .
```

The master key must **not** go into that same backup. If your installation predates 1.1.0 and the
key is in `/data/master.key`, move it to the environment variable (it is the same key, nothing is re-encrypted):

```bash
docker compose exec nexo base64 -w0 /data/master.key     # copy the output into NEXO_MASTER_KEY
docker compose up -d                                     # now it starts with the variable
docker compose exec nexo rm /data/master.key             # and remove it from the volume
```

If you start it with a different key from the one that encrypted the hosts, Nexo Server stops with a
warning instead of starting up unable to use the credentials.

**Upgrading to a new version:** change the image tag in `docker-compose.yml`
(for example `:1.1.0` → `:1.2.0`) and run:

```bash
docker compose pull && docker compose up -d
```

---

## 8. Reference: environment variables and ports

| Variable | Default | Description |
|---|---|---|
| `NEXO_ORG_NAME` | `My organization` | Name shown to users |
| `NEXO_PUBLIC_HOST` | machine hostname | Host the app will use for the SSH gateway |
| `NEXO_PUBLIC_URL` | `http://<host>:8080` | Public URL of the panel |
| `NEXO_PUBLIC_SSH_PORT` | `NEXO_SSH_PORT` | Advertised SSH port, if you publish it on a different port |
| `NEXO_SSH_PORT` / `NEXO_HTTP_PORT` | `2222` / `8080` | Internal ports |
| `NEXO_TRUST_PROXY` | `0` | `1` if running behind a reverse proxy (uses `X-Forwarded-*`) |
| `NEXO_TOKEN_HOURS` | `12` | Session lifetime in the app |
| `NEXO_WEB_HOURS` | `8` | Session lifetime in the panel |
| `NEXO_RECORD` | `1` | Record terminal sessions (can also be set per host) |
| `NEXO_ADMIN_USER` | `admin` | Username of the first administrator |
| `NEXO_ADMIN_PASSWORD` | random | Initial password of the first administrator (it must be changed on first login). If unset, a random one is printed in the log |
| `NEXO_MASTER_KEY` | file | Base64 master key (32 bytes; `python -m nexo_server gen-key`). If unset, one is generated at `/data/master.key` |
| `NEXO_MASTER_KEY_FILE` | — | Same, read from a file (Docker secret) |
| `NEXO_RECORD_DAYS` | `0` | Delete recordings older than N days (`0` = never) |

| Port | Purpose | Expose to |
|---|---|---|
| `2222/tcp` | SSH gateway (app and ssh clients) | Only those who need to connect (VPN or allowed IPs) |
| `8080/tcp` | Web panel and API | Only behind the HTTPS proxy |

---

## 9. Security model

- **Host credentials:** encrypted with AES-256-GCM; write-only in the panel; never exposed through the
  API and never sent to the user.
- **User passwords:** hashed with scrypt. **TOTP 2FA is mandatory**, and the same code is never accepted
  twice.
- **Brute force:** attempts are rate-limited per IP on both the panel and the SSH gateway.
- **App tokens:** short-lived, stored as hashes and revoked when a user is blocked.
- **Fingerprint of each target host:** pinned on first connection; if it changes, the connection is refused.
- **Panel:** `HttpOnly` and `SameSite=Strict` cookies, CSRF protection, CSP and anti-framing protection.
- **Container:** runs as an unprivileged user (uid `10001`, or whichever the platform assigns, such as
  TrueNAS's `568`); files in `/data` have `600` permissions.
- **Behind a proxy:** the last address in `X-Forwarded-For` (the one the proxy adds) is used, so
  spoofing earlier entries does not help bypass the rate limit.
- **Live permissions:** removing an access grant, deleting a host or deleting a team cuts off the affected
  open connections, and every new channel re-checks the permission.
- **App:** AES-256-GCM + scrypt vault; private keys only live in Nexo's own SSH agent; passwords are
  passed through environment variables, never on the command line.

---

## 10. Known limitations

- RDP does not go through Nexo Server yet; RDP connections from the app are direct.
- Remote forwarding (`-R`) is not allowed through the gateway.
- Recordings capture what was shown on screen, not what was typed. That way, for example, passwords
  typed at a `sudo` prompt are not stored.
- Each host's private key must be loaded without a passphrase; it is stored encrypted on the server.
- Databases are connected from the app (directly or through an SSH tunnel); Nexo Server does not manage
  or record them yet.

---

## 11. License

Nexo is distributed under the **MIT** license (see [`LICENSE`](LICENSE)).

It includes third-party components under their own licenses:

| Component | License | Location |
|---|---|---|
| [Bootstrap Icons](https://icons.getbootstrap.com) | MIT | `nexo/bi/LICENSE-bootstrap-icons.txt` |
| [asciinema-player](https://github.com/asciinema/asciinema-player) | Apache-2.0 | `server/nexo_server/static/LICENSE-asciinema-player.txt` |
