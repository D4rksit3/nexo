# Nexo Server: cambios

Las versiones del servidor se publican como imagen en `ghcr.io/d4rksit3/nexo-server` a partir de las
etiquetas `server-vX.Y.Z`.

## 1.1.1 (2026-11-30)

- Panel en **inglés y español**: se elige solo según el idioma del navegador, y se puede cambiar con
  el selector ES · EN (queda guardado en una cookie). La invitación a usuarios nuevos sale en el
  idioma del panel
- Los mensajes de la puerta SSH que ven los clientes `ssh` (contraseña, 2FA, permisos) van en ambos
  idiomas

## 1.1.0 (2026-11-30)

- Imagen publicada en GHCR para amd64 y arm64. Corre con cualquier uid (por ejemplo 568, el de TrueNAS)
- Health check liviano: `python -m nexo_server.health`
- Llave maestra por `NEXO_MASTER_KEY` o `NEXO_MASTER_KEY_FILE`, con `python -m nexo_server gen-key`. Si
  la llave no descifra las credenciales guardadas, el servidor se detiene con un aviso
- `NEXO_RECORD_DAYS`: borra las grabaciones más antiguas que N días
- Página pública `/descargar` con la app Nexo para Ubuntu (Snap Store, .deb) y Windows (Microsoft Store,
  instalador), y una invitación lista para copiar al crear un usuario
- **Hosts → Importar** desde MobaXterm, mRemoteNG, PuTTY, KiTTY y Remmina, con credencial común
  opcional y acceso para un equipo
- API: `/api/v1/info` informa `api` y `min_client`; las apps demasiado antiguas reciben 426 con el
  enlace de descarga
- Seguridad: la contraseña temporal ya no viaja en la URL; detrás de un proxy se usa la última
  dirección de `X-Forwarded-For`; quitar un acceso, eliminar un host o un equipo corta las conexiones
  afectadas y cada canal nuevo revalida el permiso; la puerta SSH rechaza a quien no cambió la
  contraseña temporal
- Dependencias: asyncssh 2.24.2, aiohttp 3.14.5, cryptography 50.0.2

## 1.0.0 (2026-11-25)

- Primera versión: puerta SSH (terminal, comandos, SFTP y túneles `-L`/`-D`) con credenciales cifradas
  que nunca llegan al usuario, panel web con 2FA obligatorio, usuarios, equipos, permisos por host,
  bloqueo inmediato, grabación de sesiones y auditoría
