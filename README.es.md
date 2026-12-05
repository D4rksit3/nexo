<p align="center">
  <img src="nexo/nexo.svg" width="96" alt="Nexo">
</p>

<h1 align="center">Nexo</h1>

**Español** · [English](README.md)

<p align="center">
  <b>Cliente SSH · SFTP · túneles · RDP · bases de datos</b> con bóveda cifrada, y <b>Nexo Server</b>: un servidor de acceso
  autoalojado para que tu organización controle quién entra a qué servidor <b>sin entregar llaves</b>.
</p>

<p align="center">
  <a href="https://snapcraft.io/nexo">
    <img alt="Disponible en la Snap Store" src="https://snapcraft.io/static/images/badges/es/snap-store-black.svg" height="56">
  </a>
  &nbsp;
  <a href="https://apps.microsoft.com/detail/9pdvlkh7q281?mode=direct">
    <img alt="Obtener en Microsoft Store" src="https://get.microsoft.com/images/es%20dark.svg" height="56">
  </a>
  &nbsp;
  <a href="https://apps.truenas.com/catalog/nexo-server_community/">
    <img alt="Nexo Server en TrueNAS Apps" src="docs/img/badges/truenas-catalog-es.svg" height="56">
  </a>
</p>

<p align="center">
  <img src="docs/img/nexo-todo-en-uno.png" alt="Nexo: todas las funciones en una imagen" width="960">
</p>

---

## Índice

1. [Qué es Nexo](#1-qué-es-nexo)
2. [Capturas](#2-capturas)
3. [Instalar la app de escritorio (paso a paso)](#3-instalar-la-app-de-escritorio-paso-a-paso)
4. [Montar Nexo Server para tu organización (paso a paso)](#4-montar-nexo-server-para-tu-organización-paso-a-paso)
5. [Cómo se conectan los usuarios](#5-cómo-se-conectan-los-usuarios)
6. [Operación diaria: bloquear, auditar, grabaciones](#6-operación-diaria-bloquear-auditar-grabaciones)
7. [Respaldos y actualizaciones](#7-respaldos-y-actualizaciones)
8. [Referencia: variables y puertos](#8-referencia-variables-y-puertos)
9. [Modelo de seguridad](#9-modelo-de-seguridad)
10. [Limitaciones conocidas](#10-limitaciones-conocidas)
11. [Licencia](#11-licencia)

---

## 1. Qué es Nexo

Nexo tiene dos piezas que puedes usar juntas o por separado:

| Pieza | Para quién | Qué hace |
|---|---|---|
| **App Nexo** (escritorio, Linux) | Cualquier persona que administra servidores | Hosts, llaves, terminal con pantalla dividida, SFTP, túneles y RDP. Todo se guarda en una bóveda local cifrada. |
| **Nexo Server** (Docker) | Organizaciones | Guarda las credenciales de los servidores y da acceso por persona o equipo, con 2FA, bloqueo inmediato, grabación de sesiones y auditoría. |

```
  App Nexo / ssh (cada persona)        Nexo Server (Docker)                         Tus servidores
  ─────────────────────────────        ─────────────────────────────────            ──────────────
  usuario + contraseña + 2FA     ──▶   API: valida y entrega un token temporal
  terminal / sftp / túnel        ──▶   Puerta SSH :2222 ── abre la sesión con  ──▶  web-01
                                         · revisa permisos   credenciales que       db-01
                                         · graba la sesión   nunca salen de aquí    erp-prod
  Administrador (navegador)      ──▶   Panel web: usuarios, hosts, permisos, bloqueo,
                                         sesiones en vivo, grabaciones y auditoría
```

**Funciones principales**

- 🔐 **Bóveda cifrada** (AES-256-GCM + scrypt) con contraseña maestra y autobloqueo.
- 🖥️ **Terminal** con pestañas y **pantalla dividida**: arrastra una pestaña al borde de otra terminal
  para ponerla al costado.
- 📁 **SFTP en dos paneles**: a la izquierda tus archivos, a la derecha los del servidor. Arrastra de un
  lado a otro, o usa **Subir →** / **← Bajar**; pregunta antes de reemplazar y se puede cancelar. Los
  archivos remotos se editan con tu editor y se suben solos al guardar.
- 🔀 **Túneles** locales, remotos y SOCKS; **saltos** por bastión con llave o contraseña.
- 🪟 **RDP** dentro de la app, en una pestaña: sin programas externos (motor [aardwolf](https://github.com/skelsec/aardwolf), MIT). NLA, portapapeles de texto, pantalla completa y Ctrl+Alt+Supr. Se ajusta solo al tamaño de la ventana. Opción de **Remote Credential Guard** por host (entras con Kerberos y la contraseña no viaja al servidor), en Windows y en Linux, sin FreeRDP.
- 🗄️ **Bases de datos**: PostgreSQL, MySQL/MariaDB, SQL Server, MongoDB y Redis, con árbol de objetos,
  editor con resaltado, resultados en tabla, exportación a CSV, modo **solo lectura** y **túnel SSH
  automático**.
- 🔑 **Llaves SSH**: genera e importa; se cargan en un agente propio y nunca se escriben
  descifradas en disco.
- 🏢 **Organizaciones**: te conectas a un Nexo Server y ves solo lo que te asignaron.
- 📁 **Grupos en árbol**: subcarpetas dentro de cada grupo, que se mueven arrastrando su encabezado.
- 📥 **Importa tus conexiones** de MobaXterm, mRemoteNG (con sus contraseñas), PuTTY/KiTTY, Remmina,
  archivos `.rdp` y `~/.ssh/config`. **Exporta** a un archivo `.nexo` cifrado para llevarlas a otro equipo.
- ⌨️ Paleta de comandos (`Ctrl+K`), grupos con iconos, 14 temas y colores de acento. `Ctrl+D` cierra la pestaña, como en cualquier terminal.

---

## 2. Capturas

### App de escritorio

| Inicio y hosts recientes | Paleta de comandos (`Ctrl+K`) |
|---|---|
| ![Inicio](docs/img/app-02-inicio.png) | ![Paleta](docs/img/app-04-paleta.png) |

| Temas y colores de acento | Organizaciones (Nexo Server) |
|---|---|
| ![Temas](docs/img/app-05-temas.png) | ![Organizaciones](docs/img/app-06-organizaciones.png) |

| Base de datos (PostgreSQL) | Base de datos (MongoDB) |
|---|---|
| ![PostgreSQL](docs/img/app-08-postgres.png) | ![MongoDB](docs/img/app-09-mongodb.png) |

### Panel web de Nexo Server

| Resumen | Usuarios (bloquear con un clic) |
|---|---|
| ![Resumen](docs/img/web-03-resumen.png) | ![Usuarios](docs/img/web-04-usuarios.png) |

| Permisos por host | Grabación de una sesión |
|---|---|
| ![Permisos](docs/img/web-05-host-permisos.png) | ![Grabación](docs/img/web-07-grabacion.png) |

---

## 3. Instalar la app de escritorio (paso a paso)

> Probada en **Ubuntu 24.04 / 26.04**. Funciona en distribuciones con GTK 3 y VTE.
> En **Windows 10 (21H2+) / 11** se instala con un asistente que la ejecuta sobre WSL2 (opción C).

### Paso 1 — Descargar e instalar

**Opción A: paquete listo (recomendado)**

1. Entra a **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** y descarga `nexo_<versión>_amd64.deb`.
2. Instálalo (apt baja solo las dependencias):

   ```bash
   sudo apt install ./nexo_*_amd64.deb
   ```

**Opción A2: Fedora (`.rpm`)**

Desde **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** descarga `nexo-<versión>-1.fc<N>.x86_64.rpm`
e instálalo (dnf baja las dependencias, incluidos FreeRDP y sshpass):

```bash
sudo dnf install ./nexo-*.x86_64.rpm
```

El paquete se arma para una versión concreta de Fedora (por ahora Fedora 45: el `fc<N>` del nombre),
porque el motor RDP va compilado para el Python de esa versión. Para generarlo para otra:
`FEDORA=44 ./packaging/build-rpm.sh` (necesita Docker).

**Opción B: generar el paquete desde el código**

```bash
git clone https://github.com/D4rksit3/nexo.git
cd nexo
./packaging/build-deb.sh            # crea dist/nexo_<versión>_<arquitectura>.deb (descarga aardwolf con pip)
sudo apt install ./dist/nexo_*_amd64.deb
```

**Opción B2: Snap (App Center de Ubuntu)**

<a href="https://snapcraft.io/nexo">
  <img alt="Disponible en la Snap Store" src="https://snapcraft.io/static/images/badges/es/snap-store-black.svg">
</a>

```bash
sudo snap install nexo
```

También aparece buscando «Nexo» en el **App Center**. El snap trae todo dentro: ssh, sshpass,
el motor RDP, los controladores de bases de datos y las fuentes. Se actualiza solo. Diferencias con el `.deb`:

- Corre aislado: no ve tus carpetas ocultas. «Importar `~/.ssh/config`» y «Importar llave» abren el
  selector de archivos para que elijas el archivo (pulsa `Ctrl+H` para ver las carpetas ocultas).
- Su bóveda es independiente de la del `.deb` (`~/snap/nexo/`). Si cambias de una a otra, vuelve a
  importar tus hosts.
- La **terminal local** también corre aislada. Para administrar tu propio equipo usa la terminal del sistema.

Para generar el snap desde el código: `snapcraft pack` (necesita `snapcraft` y LXD).

**Opción C: Windows 10 (21H2 o superior) / 11**

Nexo usa componentes de Linux (la terminal VTE, `sshpass`, `ssh-agent`), así que en Windows corre
dentro de **WSL2**. Las ventanas se muestran como las de cualquier programa de Windows gracias a WSLg.
El instalador lo prepara todo:

1. En **[Releases](https://github.com/D4rksit3/nexo/releases/latest)** descarga `NexoSetup-<versión>.exe`.
2. Ejecútalo. Windows puede mostrar *«Windows protegió su PC»* porque el instalador no está firmado:
   pulsa **Más información → Ejecutar de todas formas**.
3. El asistente:
   - activa **WSL** si no lo tienes. Pide permiso de administrador y **reiniciar**; al volver a
     iniciar sesión la instalación continúa sola;
   - descarga **Ubuntu 24.04 oficial para WSL** (unos 350 MB, solo la primera vez) y comprueba su
     **SHA256**;
   - crea una distribución WSL propia llamada **«Nexo»**, sin tocar otras que ya tengas, e instala
     la app dentro.
4. Abre **Nexo** desde el menú Inicio.

- **Actualizar:** ejecuta el `NexoSetup` de la versión nueva; conserva tu bóveda.
- **Desinstalar:** *Configuración → Aplicaciones → Nexo*. Antes de borrar, guarda una copia de la
  bóveda (sigue cifrada) en `Documentos\Nexo-respaldo-<fecha>.tar.gz`.
- **Sin instalador:** `nexo-windows-<versión>.zip` trae lo mismo; descomprímelo y ejecuta
  `Instalar-Nexo.cmd`.
- **Dónde quedan tus datos:** `\\wsl$\Nexo\home\nexo\.local\share\nexo`. Registro de instalación:
  `%LOCALAPPDATA%\Nexo\instalacion.log`.

Para generar los paquetes de Windows desde Linux: `./packaging/build-windows.sh` (necesita Docker).

En Linux, recomendado para todas las funciones: `sudo apt install sshpass`. Sirve para
contraseñas y organizaciones. El RDP ya viene dentro de Nexo.

### Paso 2 — Abrir Nexo y crear tu bóveda

Abre **Nexo** desde el menú de aplicaciones o escribe `nexo` en una terminal. La primera vez te pide
crear una **contraseña maestra**: cifra todo lo que guardes y **no se puede recuperar** si la olvidas.

<img src="docs/img/app-01-bloqueo.png" alt="Crear bóveda" width="720">

### Paso 3 — Agregar tus servidores

- **Uno por uno:** botón **+** del panel *Hosts*. Eliges protocolo (SSH o RDP), dirección, usuario,
  llave o contraseña, grupo e icono.
- **Todos de una vez:** menú de ajustes → **Importar conexiones…**. Trae tus hosts de MobaXterm
  (`.mxtsessions`), mRemoteNG (`confCons.xml`), PuTTY/KiTTY, Remmina, archivos `.rdp`, `~/.ssh/config`
  (con sus llaves) o un archivo `.nexo`. Quedan en una carpeta con el nombre de la app, con sus subcarpetas.
- **Llevarlos a otro equipo:** menú de ajustes → **Exportar conexiones…** guarda todo (o una carpeta) en un
  archivo `.nexo`, cifrado con la contraseña que elijas. Se abre en Nexo para Linux o Windows.

<img src="docs/img/app-07-nuevo-host.png" alt="Nuevo host" width="720">

### Paso 4 — Conectar

- Haz **doble clic** en un host o usa **`Ctrl+K`** y escribe su nombre.
- **Dividir la pantalla:** arrastra una pestaña al borde izquierdo, derecho, superior o inferior de la
  terminal. También sirve `Ctrl+Shift+E` (derecha) o `Ctrl+Shift+O` (abajo).
- **SFTP:** botón de carpeta en cada host, o en la barra de una terminal SSH abierta. Se abre en dos
  paneles: **Este equipo** (izquierda) y el servidor (derecha).
  - Arrastra archivos o carpetas de un panel al otro; si los sueltas sobre una carpeta, van dentro.
  - **Subir →** (`Ctrl+→`) y **← Bajar** (`Ctrl+←`) copian la selección a la carpeta abierta del otro lado.
  - Si algo ya existe, eliges **Reemplazar** u **Omitir existentes**. Lo que se cancela o se corta no
    deja archivos a medias: se transfiere con nombre temporal y se renombra al terminar.
  - En **Este equipo**, eliminar manda a la **papelera**; `Ctrl+H` muestra los ocultos.
  - Los archivos del servidor que abres se suben solos al guardar.
- **Ocultar el panel** y ver solo la consola: `F9`.

### Paso 5 — Bases de datos

1. Botón **+** → en **Protocolo** elige el motor: PostgreSQL, MySQL/MariaDB, SQL Server, MongoDB o Redis.
   El puerto se completa solo.
2. Escribe la dirección, el usuario y la contraseña. En la pestaña **Base de datos** indica la base
   inicial y, si quieres, activa:
   - **Solo lectura:** recomendado para producción. Bloquea `INSERT`, `UPDATE`, `DELETE`, `$out`, `SET`
     y otras escrituras.
   - **TLS/SSL:** si el servidor lo exige.
   - **Base de autenticación** (solo MongoDB): normalmente `admin`.
3. Si la base **no está expuesta** a tu red, elige en **«Saltar por»** un host SSH que sí llegue a
   ella. Nexo abre un túnel automático al conectar y lo cierra al salir. Puede ser un host de tu
   organización con permiso de túneles.
4. Doble clic: a la izquierda aparecen bases, esquemas, tablas, colecciones o claves. Doble clic en
   una tabla muestra sus filas; **`Ctrl+Enter`** ejecuta la consulta (o lo que tengas seleccionado).

| Motor | Qué escribes en el editor |
|---|---|
| PostgreSQL / MySQL / SQL Server | SQL normal; varias sentencias separadas por `;` |
| MongoDB | Un filtro JSON para la colección elegida, o `coleccion.find({...})`, `coleccion.count({...})`, `coleccion.aggregate([...])` |
| Redis | Un comando por línea: `GET clave`, `HGETALL usuario:1`, `SCAN 0 MATCH sesion:*` |

Los controladores se instalan con el paquete (recomendados). Si te falta alguno, la app te dice cuál:
`sudo apt install python3-psycopg2 python3-pymysql python3-pymssql python3-pymongo python3-redis`.

### Actualizaciones

Al abrirse, y luego cada 12 horas, Nexo consulta en GitHub si hay una versión nueva. Si la hay, aparece
el botón **«Actualización x.y.z»** en la barra superior. El aviso explica qué cambió y cómo actualizar
según cómo lo instalaste:

- **Snap:** cierra Nexo y vuelve a abrirlo, o ejecuta `sudo snap refresh nexo`.
- **`.deb`:** trae el comando para copiar y pegar.
- **`.rpm`:** trae el comando `sudo dnf install …` con el paquete nuevo.
- **Windows:** trae el enlace al instalador nuevo.

**Panel «Versiones»** (el cohete al pie de la barra lateral; se ilumina cuando hay algo nuevo): lista
todas las versiones publicadas en GitHub con su fecha y novedades, y marca cuál tienes instalada.

- **Nueva:** botón **Actualizar** con el comando para tu tipo de instalación.
- **Anterior:** **Volver a esta**, por si una versión te da problemas (en `.deb` usa `--allow-downgrades`;
  en snap, `sudo snap revert nexo`).
- Si instalaste desde GitHub, cada versión trae su **descarga directa** (`.deb`, `.rpm`, o `.exe`/`.zip` en Windows).

La consulta es una petición anónima a la API pública de GitHub; no envía nada de tu bóveda ni de tu
equipo. Se desactiva en **Ajustes → Avisarme de actualizaciones**, y **Ajustes → Buscar
actualizaciones** la lanza a mano.

---

## 4. Montar Nexo Server para tu organización (paso a paso)

### Paso 1 — Requisitos

- Un servidor Linux con **Docker** y **Docker Compose**. Basta 1 vCPU y 1 GB de RAM.
- Que ese servidor **llegue por red** (o VPN) a los hosts que vas a administrar.
- Un **dominio** y un proxy con **HTTPS** para el panel: Nginx, Nginx Proxy Manager, Traefik o Caddy.

### Paso 2 — Descargar el docker-compose

La imagen está publicada en `ghcr.io/d4rksit3/nexo-server` (amd64 y arm64), así que no hace falta
compilar nada:

```bash
mkdir nexo-server && cd nexo-server
curl -fsSLO https://raw.githubusercontent.com/D4rksit3/nexo/main/server/docker-compose.yml
```

> **TrueNAS SCALE:** Nexo Server está en el catálogo oficial de apps de la comunidad. Ve a
> *Apps → Discover Apps*, busca **Nexo Server** e instálala ([ficha del catálogo](https://apps.truenas.com/catalog/nexo-server_community/)). Ahí no
> necesitas este archivo compose.
>
> <a href="https://apps.truenas.com/catalog/nexo-server_community/"><img alt="Nexo Server en TrueNAS Apps" src="docs/img/badges/truenas-catalog-es.svg" height="44"></a>
>
> Si prefieres montarla como app personalizada, usa *Custom App → Install via YAML*, pega ese mismo
> archivo y cambia el volumen por un dataset (`/mnt/<pool>/apps/nexo-server:/data`). Funciona con el
> usuario `568` de TrueNAS: el contenedor solo necesita poder escribir en `/data`.

### Paso 3 — Configurar

Primero genera la **llave maestra**, la que cifra las credenciales de tus servidores:

```bash
docker run --rm ghcr.io/d4rksit3/nexo-server:1.1.3 python -m nexo_server gen-key
```

Guárdala en tu gestor de contraseñas, **fuera** del servidor: sin ella las credenciales no se pueden
recuperar, y si queda en el mismo respaldo que la base, quien tenga el respaldo puede descifrarlas.

Después edita `docker-compose.yml` y cambia como mínimo estas variables:

```yaml
    environment:
      NEXO_ORG_NAME: "Acme Corp"                     # nombre que verán los usuarios
      NEXO_PUBLIC_HOST: "nexo.acme.com"              # dónde se conectan por SSH
      NEXO_PUBLIC_URL: "https://nexo.acme.com"       # dirección del panel (con HTTPS)
      NEXO_TRUST_PROXY: "1"                          # si está detrás de un proxy
      NEXO_MASTER_KEY: "la-llave-de-gen-key"
```

En Docker Swarm o con *secrets* puedes usar `NEXO_MASTER_KEY_FILE=/run/secrets/nexo_key` en su lugar.

Todas las opciones están en la [referencia](#8-referencia-variables-y-puertos).

### Paso 4 — Levantar el servidor

```bash
docker compose up -d
docker compose logs nexo
```

En el registro verás la **contraseña temporal del primer administrador** (el mensaje sale en inglés):

```
================================================================
  Nexo Server: first administrator created
  username: admin
  password: Xk3...   (temporary; you will be asked to change it and enable 2FA)
================================================================
```

Comprueba que esté sano con `docker compose ps`, que debe mostrar `healthy`.

### Paso 5 — Publicar el panel con HTTPS

El panel escucha en el puerto `8080` del servidor. Publícalo con tu proxy, por ejemplo con **Nginx**:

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

Con **Nginx Proxy Manager**:
1. *Proxy Hosts* → *Add Proxy Host*: dominio `nexo.acme.com`, destino `http://<IP-del-servidor>:8080`.
2. Pestaña *SSL*: solicita un certificado de Let's Encrypt y activa *Force SSL*.

El **puerto `2222`** (puerta SSH) se expone directo, sin proxy HTTP. Ábrelo solo a quienes deban
conectarse, idealmente por VPN o con una lista de IPs permitidas en el firewall.

### Paso 6 — Primer ingreso del administrador

El panel está en **español e inglés**: toma el idioma del navegador y se cambia con el selector
**ES · EN**.

1. Abre `https://nexo.acme.com` y entra con `admin` y la contraseña temporal.

   <img src="docs/img/web-01-login.png" alt="Ingreso" width="640">

2. **Activa el 2FA**, que es obligatorio: escanea el código con Google Authenticator, Microsoft
   Authenticator o similar, y escribe los 6 dígitos.

   <img src="docs/img/web-02-2fa.png" alt="Activar 2FA" width="640">

3. Cambia la contraseña temporal por una propia.

### Paso 7 — Cargar los servidores

**Hosts → + Nuevo host**:
- **Nombre:** el que verán los usuarios (`erp-prod`).
- **Dirección y puerto:** cómo llega Nexo Server a ese host.
- **Usuario en el servidor:** la cuenta que usará la puerta (`deploy`, `ubuntu`…).
- **Credencial:** la llave privada (sin frase) o la contraseña. Se guarda **cifrada** y **no se vuelve
  a mostrar**.
- **Grabar sesiones:** sí o no.

La primera conexión fija la huella del servidor. Si después cambia, Nexo rechaza la conexión hasta
que un administrador la revise.

**¿Ya los tienes en otra app?** **Hosts → Importar** trae las conexiones SSH de **MobaXterm**
(`.mxtsessions` / `MobaXterm.ini`), **mRemoteNG** (`confCons.xml`, con sus contraseñas), **PuTTY** y
**KiTTY** (`.reg`) y **Remmina**. Quedan en un grupo con el nombre de esa app y su árbol de carpetas.
Como MobaXterm y PuTTY no exportan contraseñas ni llaves, puedes cargar una **credencial común** que
se aplica a las que no traigan la suya, y dar acceso a un equipo en el mismo paso. Las repetidas se
saltan, y las de RDP o VNC se informan pero no se importan, porque la puerta solo maneja SSH.

### Paso 8 — Crear usuarios y equipos

- **Usuarios → Nuevo usuario:** se genera una contraseña temporal y una **invitación lista para
  copiar**, con los enlaces para instalar la app (Snap Store y Microsoft Store), la dirección del panel
  y los pasos. La contraseña se muestra **una sola vez** y no queda guardada en ningún lado: envíala
  por un canal privado. En su primer ingreso al panel la persona la cambiará y activará su 2FA.
- **Equipos:** agrupa personas (Soporte, Desarrollo, Proveedor X…) para dar permisos en bloque. Los
  miembros se asignan al editar cada usuario.

<img src="docs/img/web-04-usuarios.png" alt="Usuarios" width="760">

### Paso 9 — Dar acceso

En la ficha de cada host, **«Dar acceso a»** una persona o un equipo y marca los permisos:

| Permiso | Permite |
|---|---|
| **Terminal** | Sesión interactiva y comandos (grabados) |
| **SFTP** | Transferir archivos |
| **Túneles** | Reenvíos `-L` / `-D`, por ejemplo hacia una base de datos o un panel interno |

<img src="docs/img/web-05-host-permisos.png" alt="Permisos por host" width="760">

---

## 5. Cómo se conectan los usuarios

### Con la app Nexo (recomendado)

Cada persona necesita la app, que es gratuita: en **Ubuntu** desde la Snap Store
(`sudo snap install nexo`) o el `.deb`, y en **Windows 10/11** desde la Microsoft Store o el
instalador. El panel tiene una página pública, `https://nexo.acme.com/download`, que muestra primero
la opción de su sistema y los pasos siguientes.

1. En la app, icono del **edificio** en la barra izquierda → **+ (Conectar a una organización)**.
2. Escribe la URL del panel (`https://nexo.acme.com`), tu usuario, tu contraseña y el código 2FA.
3. Aparecen los hosts que te asignaron, en su propio grupo. Doble clic para entrar; también puedes
   abrir SFTP y dividir la pantalla como con cualquier host.

<img src="docs/img/app-06-organizaciones.png" alt="Organizaciones en la app" width="760">

La sesión de la app dura `NEXO_TOKEN_HOURS` horas (12 por defecto). Después pide de nuevo el 2FA.

Si alguien usa una versión de la app demasiado antigua para el servidor, el ingreso le responde
con el enlace de descarga en vez de fallar sin explicación.

### Con cualquier cliente SSH

```bash
ssh  -p 2222 usuario:erp-prod@nexo.acme.com                    # pide contraseña + código 2FA
sftp -P 2222 usuario:erp-prod@nexo.acme.com
ssh  -p 2222 -L 5433:127.0.0.1:5432 usuario:pg-main@nexo.acme.com   # túnel (si tiene permiso)
```

Cada usuario ve sus comandos exactos en la página **Mi acceso** del panel.

---

## 6. Operación diaria: bloquear, auditar, grabaciones

- **Bloquear a alguien:** en *Usuarios* → **Bloquear**. Sus sesiones abiertas se cortan **en ese
  momento** y sus tokens quedan anulados. No hace falta tocar llaves en ningún servidor.
- **Quitar un acceso puntual:** en la ficha del host → **Quitar**.
- **Sesiones:** quién está conectado ahora, desde qué IP y cuánto tráfico movió. Desde ahí puedes
  **cortar** una sesión.
- **Grabaciones:** botón **Ver grabación** para reproducir la terminal tal como la vio el usuario, o
  descargarla en formato `.cast`.
- **Auditoría:** ingresos, intentos fallidos, accesos denegados y cada cambio de administración.

| Sesiones | Grabación |
|---|---|
| ![Sesiones](docs/img/web-06-sesiones.png) | ![Grabación](docs/img/web-07-grabacion.png) |

**Administración por consola** (por ejemplo, si un administrador perdió su teléfono):

```bash
docker compose exec nexo python -m nexo_server create-admin otro_admin
docker compose exec nexo python -m nexo_server reset-2fa usuario
docker compose exec nexo python -m nexo_server unblock usuario
```

---

## 7. Respaldos y actualizaciones

Todo el estado vive en el volumen `nexo-data` (`/data` dentro del contenedor):

| Archivo | Contenido |
|---|---|
| `nexo.db` | Usuarios, equipos, hosts, permisos, sesiones y auditoría |
| `master.key` | Solo si no definiste `NEXO_MASTER_KEY`: la llave que cifra las credenciales. **Sin ella no se pueden recuperar.** |
| `ssh_host_ed25519_key` | Identidad de la puerta SSH. Si cambia, los clientes ven una alerta. |
| `recordings/` | Grabaciones `.cast` |

**Respaldo:**

```bash
docker run --rm -v nexo-data:/data -v "$PWD":/respaldo alpine \
  tar czf /respaldo/nexo-$(date +%F).tar.gz -C /data .
```

La llave maestra **no** debe ir en ese mismo respaldo. Si tu instalación es anterior a la 1.1.0 y la
llave está en `/data/master.key`, pásala a la variable (es la misma llave, nada se vuelve a cifrar):

```bash
docker compose exec nexo base64 -w0 /data/master.key     # copia el resultado a NEXO_MASTER_KEY
docker compose up -d                                     # ya arranca con la variable
docker compose exec nexo rm /data/master.key             # y quítala del volumen
```

Si arrancas con una llave distinta de la que cifró los hosts, Nexo Server se detiene con un aviso en
vez de arrancar sin poder usar las credenciales.

**Actualizar a una versión nueva:** cambia la etiqueta de la imagen en el `docker-compose.yml`
(por ejemplo `:1.1.0` → `:1.2.0`) y:

```bash
docker compose pull && docker compose up -d
```

---

## 8. Referencia: variables y puertos

| Variable | Predeterminado | Descripción |
|---|---|---|
| `NEXO_ORG_NAME` | `My organization` | Nombre visible para los usuarios |
| `NEXO_PUBLIC_HOST` | nombre del equipo | Host que la app usará para la puerta SSH |
| `NEXO_PUBLIC_URL` | `http://<host>:8080` | URL pública del panel |
| `NEXO_PUBLIC_SSH_PORT` | `NEXO_SSH_PORT` | Puerto SSH anunciado, si lo publicas en otro puerto |
| `NEXO_SSH_PORT` / `NEXO_HTTP_PORT` | `2222` / `8080` | Puertos internos |
| `NEXO_TRUST_PROXY` | `0` | `1` si está detrás de un proxy (usa `X-Forwarded-*`) |
| `NEXO_TOKEN_HOURS` | `12` | Duración de la sesión en la app |
| `NEXO_WEB_HOURS` | `8` | Duración de la sesión en el panel |
| `NEXO_RECORD` | `1` | Grabar sesiones de terminal (también se elige por host) |
| `NEXO_ADMIN_USER` | `admin` | Nombre del primer administrador |
| `NEXO_ADMIN_PASSWORD` | al azar | Contraseña inicial del primer administrador (se cambia en el primer ingreso). Sin ella se genera una y sale en el registro |
| `NEXO_MASTER_KEY` | archivo | Llave maestra en base64 (32 bytes; `python -m nexo_server gen-key`). Si no se define, se genera en `/data/master.key` |
| `NEXO_MASTER_KEY_FILE` | — | Lo mismo, leída de un archivo (secreto de Docker) |
| `NEXO_RECORD_DAYS` | `0` | Borra las grabaciones con más de N días (`0` = nunca) |

| Puerto | Uso | Exponer |
|---|---|---|
| `2222/tcp` | Puerta SSH (app y clientes ssh) | Solo a quienes deban conectarse (VPN o IPs permitidas) |
| `8080/tcp` | Panel web y API | Solo detrás del proxy HTTPS |

---

## 9. Modelo de seguridad

- **Credenciales de los hosts:** cifradas con AES-256-GCM; de solo escritura en el panel; nunca salen
  por la API ni llegan al usuario.
- **Contraseñas de usuario:** con scrypt. El **2FA TOTP es obligatorio** y un mismo código no se acepta
  dos veces.
- **Fuerza bruta:** se limitan los intentos por IP en el panel y en la puerta SSH.
- **Tokens de la app:** temporales, guardados como hash y anulados al bloquear.
- **Huella de cada host destino:** se fija en la primera conexión; si cambia, se rechaza.
- **Panel:** cookies `HttpOnly` y `SameSite=Strict`, CSRF, CSP y protección contra iframes.
- **Contenedor:** usuario sin privilegios (uid `10001`, o el que asigne la plataforma, como el `568`
  de TrueNAS); los archivos de `/data` tienen permiso `600`.
- **Detrás de un proxy:** se toma la última dirección de `X-Forwarded-For`, la que agrega el proxy, así
  que falsificar las anteriores no sirve para esquivar el límite de intentos.
- **Permisos en vivo:** quitar un acceso, eliminar un host o un equipo corta las conexiones abiertas
  afectadas, y cada canal nuevo vuelve a comprobar el permiso.
- **App:** bóveda AES-256-GCM + scrypt; las llaves privadas solo viven en un agente SSH propio; las
  contraseñas se pasan por variables de entorno, nunca en la línea de comandos.

---

## 10. Limitaciones conocidas

- RDP todavía no pasa por Nexo Server; las conexiones RDP de la app son directas.
- No se permiten reenvíos remotos (`-R`) a través de la puerta.
- Las grabaciones guardan lo que se vio en pantalla, no lo que se tecleó. Así no quedan, por ejemplo,
  las contraseñas que se escriben en `sudo`.
- La llave privada de cada host debe cargarse sin frase de paso; queda cifrada en el servidor.
- Las bases de datos se conectan desde la app (directo o por túnel SSH); Nexo Server todavía no las
  administra ni las graba.

---

## 11. Licencia

Nexo se distribuye bajo la licencia **MIT** (ver [`LICENSE`](LICENSE)).

Incluye componentes de terceros con sus propias licencias:

| Componente | Licencia | Ubicación |
|---|---|---|
| [Bootstrap Icons](https://icons.getbootstrap.com) | MIT | `nexo/bi/LICENSE-bootstrap-icons.txt` |
| [asciinema-player](https://github.com/asciinema/asciinema-player) | Apache-2.0 | `server/nexo_server/static/LICENSE-asciinema-player.txt` |
