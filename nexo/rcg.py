"""Remote Credential Guard nativo para el motor RDP de Nexo (aardwolf), sin FreeRDP.

Con Remote Credential Guard la contraseña nunca viaja al servidor: el cliente se autentica
con Kerberos y le entrega al servidor solo tickets ([MS-CSSP] TSRemoteGuardCreds). Cuando
el servidor necesita usar esa identidad (por ejemplo para abrir otro recurso de la red) le
pide al cliente, por el canal virtual MS-RDPEAR, que haga la criptografía con las claves de
sesión y le devuelva el resultado.

Piezas:
  * get_tickets(): TGT (con la contraseña guardada o del caché de `kinit`), ticket de servicio
    TERMSRV/ y HOST/ del servidor y un TGT reenviable para el servidor (KRB-CRED).
  * RemoteGuardAuth: reemplaza al CredSSP de asyauth en aardwolf (mismo método authenticate)
    con SPNEGO + Kerberos y envía TSCredentials tipo 6.
  * RdpearChannel: el canal dinámico "Microsoft::Windows::RDS::AuthRedirection".

Referencias: [MS-CSSP], [MS-RDPEAR], RFC 4120/4121/4178 y la implementación de FreeRDP
(channels/rdpear), contra cuyos vectores de prueba se valida el NDR de este módulo.
"""
import datetime
import logging
import os
import secrets
import socket
import struct

from asn1crypto import core

# --- constantes -------------------------------------------------------------------------

RDPEAR_CHANNEL = "Microsoft::Windows::RDS::AuthRedirection"
PKG_KERBEROS = "Kerberos".encode("utf-16-le")
PKG_NTLM = "NTLM".encode("utf-16-le")
OID_SPNEGO = "1.3.6.1.5.5.2"
OID_KRB5 = "1.2.840.113554.1.2.2"
OID_MSKRB5 = "1.2.840.48018.1.2.2"
KRB5_OID_DER = bytes.fromhex("06092a864886f712010202")

KERB_TICKET_LOGON = 10
KERB_LOGON_FLAG_REDIRECTED = 0x2
TS_CREDS_REMOTE_GUARD = 6

# GSS (RFC 4121)
GSS_MUTUAL, GSS_REPLAY, GSS_SEQUENCE, GSS_CONF, GSS_INTEG = 2, 4, 8, 16, 32
FLAG_SENT_BY_ACCEPTOR, FLAG_SEALED, FLAG_ACCEPTOR_SUBKEY = 1, 2, 4
KU_ACCEPTOR_SEAL, KU_ACCEPTOR_SIGN, KU_INITIATOR_SEAL, KU_INITIATOR_SIGN = 22, 23, 24, 25
KU_AP_REQ_AUTH, KU_AP_REP_ENCPART = 11, 12

# MS-RDPEAR 2.2.1.1
CALL_KERB_NEGOTIATE_VERSION = 0x100
CALL_KERB_CREATE_AP_REQ_AUTHENTICATOR = 0x103
CALL_KERB_DECRYPT_AP_REPLY = 0x104
CALL_KERB_UNPACK_KDC_REPLY_BODY = 0x105
CALL_KERB_COMPUTE_TGS_CHECKSUM = 0x106
CALL_KERB_BUILD_ENCRYPTED_AUTH_DATA = 0x107
CALL_KERB_PACK_AP_REPLY = 0x108
CALL_NTLM_NEGOTIATE_VERSION = 0x200
CALL_NTLM_LM20_GET_NTLM3_CHALLENGE_RESPONSE = 0x201
CALL_NTLM_CALCULATE_NT_RESPONSE = 0x202
CALL_NTLM_CALCULATE_USER_SESSION_KEY_NT = 0x203
CALL_NTLM_COMPARE_CREDENTIALS = 0x204

STATUS_SUCCESS = 0
STATUS_NOT_SUPPORTED = 0xC00000BB
ERROR_INVALID_DATA = 0x0D
EAR_MAGIC = 0x4EACC3C8
FILETIME_UNIX_OFFSET = 11644473600


log = logging.getLogger("nexo.rcg")


class RcgError(Exception):
    """Error de Remote Credential Guard con un texto que se le puede mostrar al usuario."""


# --- NDR (MS-RPCE 2.2.6, serialización de tipos v1) -------------------------------------
# Solo lo que usa MS-RDPEAR. Los punteros incrustados se leen al terminar la estructura que
# los contiene, en orden, y los punteros de cada referente justo después de ese referente.

class NdrReader:
    def __init__(self, data):
        self.b = bytes(data)
        self.p = 0

    def align(self, n):
        self.p = (self.p + n - 1) // n * n

    def take(self, n):
        if n < 0 or self.p + n > len(self.b):
            raise ValueError("mensaje NDR truncado")
        v = self.b[self.p:self.p + n]
        self.p += n
        return v

    def u16(self):
        self.align(2)
        return struct.unpack("<H", self.take(2))[0]

    def u32(self):
        self.align(4)
        return struct.unpack("<I", self.take(4))[0]

    def u64(self):
        self.align(8)
        return struct.unpack("<Q", self.take(8))[0]


class NdrWriter:
    def __init__(self):
        self.b = bytearray()
        self._ref = 0x20000

    def align(self, n):
        self.b += b"\0" * ((-len(self.b)) % n)

    def u16(self, v):
        self.align(2)
        self.b += struct.pack("<H", v)

    def u32(self, v):
        self.align(4)
        self.b += struct.pack("<I", v & 0xFFFFFFFF)

    def u64(self, v):
        self.align(8)
        self.b += struct.pack("<Q", v & 0xFFFFFFFFFFFFFFFF)

    def ref(self):
        r = self._ref
        self._ref += 4
        self.u32(r)
        return r

    def conformant_bytes(self, data):
        self.u32(len(data))
        self.b += data


def typeser_unwrap(buf):
    """Quita las cabeceras de serialización de tipos y devuelve los datos del objeto."""
    if len(buf) < 16 or buf[0] != 1 or buf[1] != 0x10:   # versión 1, little endian
        raise ValueError("cabecera NDR inválida")
    length = struct.unpack("<I", buf[8:12])[0]
    obj = buf[16:16 + length]
    if len(obj) < length:
        raise ValueError("objeto NDR truncado")
    return obj


def typeser_wrap(obj):
    obj = bytes(obj) + b"\0" * ((-len(obj)) % 8)
    return b"\x01\x10\x08\x00\xcc\xcc\xcc\xcc" + struct.pack("<II", len(obj), 0) + obj


# Lectores: cada uno lee la parte en línea y devuelve (valor, [lectores diferidos]).

def _rd_bytes_ptr(r, holder, key):
    ptr = r.u32()

    def deferred():
        n = r.u32()
        holder[key] = r.take(n)
    if ptr:
        return [deferred]
    holder[key] = None
    return []


def _rd_asn1(r):
    d = {"pdu": r.u32(), "count": r.u32()}
    defs = _rd_bytes_ptr(r, d, "data")
    return d, defs


def _rd_key(r):
    d = {"r1": r.u32(), "etype": r.u32(), "len": r.u32()}
    defs = _rd_bytes_ptr(r, d, "value")
    return d, defs


def _rd_unicode(r):
    r.align(4)
    length, maxlen = r.u16(), r.u16()
    ptr = r.u32()
    d = {"len": length, "max": maxlen, "text": ""}

    def deferred():
        r.u32()  # maximum count
        r.u32()  # offset
        actual = r.u32()
        d["text"] = r.take(actual * 2).decode("utf-16-le", "replace")
    return d, ([deferred] if ptr else [])


def _rd_internal_name(r):
    d = {"type": r.u16()}
    count = r.u16()
    ptr = r.u32()
    d["names"] = []

    def deferred():
        n = r.u32()
        if n != count:
            raise ValueError("KERB_RPC_INTERNAL_NAME con cantidad inconsistente")
        items, defs = [], []
        for _ in range(n):
            item, dd = _rd_unicode(r)
            items.append(item)
            defs.extend(dd)
        for fn in defs:
            fn()
        d["names"] = [i["text"] for i in items]
    return d, ([deferred] if ptr and count else [])


def _rd_u64_value(r):
    d = {"value": r.u64()}
    return d, []


def _full(r, reader):
    """Lee un referente completo: su parte en línea y después sus propios punteros."""
    val, defs = reader(r)
    for fn in defs:
        fn()
    return val


def _rd_pointees(r, pointers):
    """pointers: [(nombre, ptr, lector)] en el orden de los campos."""
    out = {}
    for name, ptr, reader in pointers:
        out[name] = _full(r, reader) if ptr else None
    return out


def decode_kerb_call(obj):
    """Objeto NDR de KerbCredIsoRemoteInput → (call_id, dict con los argumentos)."""
    r = NdrReader(obj)
    if not r.u32():
        raise ValueError("puntero superior nulo")
    r.align(8)
    call_id = r.u16()
    disc = r.u16()
    if disc != call_id:
        raise ValueError("discriminante distinto del CallId")
    a = {}
    if call_id == CALL_KERB_NEGOTIATE_VERSION:
        a["max_version"] = r.u32()
    elif call_id == CALL_KERB_CREATE_AP_REQ_AUTHENTICATOR:
        p_key = r.u32()
        a["seq"] = r.u32()
        p_cname, p_realm, p_skew, p_sub, p_ad, p_cks = (r.u32() for _ in range(6))
        a["key_usage"] = r.u32()
        a.update(_rd_pointees(r, [
            ("key", p_key, _rd_key), ("cname", p_cname, _rd_internal_name),
            ("realm", p_realm, _rd_unicode), ("skew", p_skew, _rd_u64_value),
            ("subkey", p_sub, _rd_key), ("authdata", p_ad, _rd_asn1),
            ("gss_checksum", p_cks, _rd_asn1)]))
    elif call_id == CALL_KERB_DECRYPT_AP_REPLY:
        p_rep, p_key = r.u32(), r.u32()
        a.update(_rd_pointees(r, [("reply", p_rep, _rd_asn1), ("key", p_key, _rd_key)]))
    elif call_id == CALL_KERB_UNPACK_KDC_REPLY_BODY:
        p_enc, p_key, p_str = r.u32(), r.u32(), r.u32()
        a["pdu"], a["key_usage"] = r.u32(), r.u32()
        a.update(_rd_pointees(r, [("enc", p_enc, _rd_asn1), ("key", p_key, _rd_key),
                                  ("strengthen", p_str, _rd_key)]))
    elif call_id == CALL_KERB_COMPUTE_TGS_CHECKSUM:
        p_body, p_key = r.u32(), r.u32()
        a["cksumtype"] = r.u32()
        a.update(_rd_pointees(r, [("body", p_body, _rd_asn1), ("key", p_key, _rd_key)]))
    elif call_id == CALL_KERB_BUILD_ENCRYPTED_AUTH_DATA:
        a["key_usage"] = r.u32()
        p_key, p_plain = r.u32(), r.u32()
        a.update(_rd_pointees(r, [("key", p_key, _rd_key), ("plain", p_plain, _rd_asn1)]))
    elif call_id == CALL_KERB_PACK_AP_REPLY:
        p_rep, p_body, p_key = r.u32(), r.u32(), r.u32()
        a.update(_rd_pointees(r, [("reply", p_rep, _rd_asn1), ("body", p_body, _rd_asn1),
                                  ("key", p_key, _rd_key)]))
    return call_id, a


def decode_ntlm_call_id(obj):
    r = NdrReader(obj)
    if not r.u32():
        raise ValueError("puntero superior nulo")
    return r.u16()


def _wr_asn1_inline(w, pdu, data):
    w.u32(pdu)
    w.u32(len(data))
    w.ref()


def encode_kerb_reply(call_id, status, out=None):
    """KerbCredIsoRemoteOutput → buffer con serialización de tipos.

    out según la llamada: NegotiateVersion → {"version"}; CreateApReqAuthenticator →
    {"time", "pdu", "data", "error"}; DecryptApReply/ComputeTgsChecksum/BuildEncryptedAuthData →
    {"pdu", "data"}; UnpackKdcReplyBody → {"error", "pdu", "data"}; PackApReply → {"data"}.
    Sin out (llamada no soportada) se escribe sin brazo."""
    w = NdrWriter()
    w.ref()
    w.align(8)
    w.u16(call_id)
    w.u32(status)
    w.u16(call_id)
    if out is not None:
        if call_id == CALL_KERB_NEGOTIATE_VERSION:
            w.u32(out["version"])
        elif call_id == CALL_KERB_CREATE_AP_REQ_AUTHENTICATOR:
            w.u64(out["time"])
            _wr_asn1_inline(w, out["pdu"], out["data"])
            w.u32(out["error"])
            w.conformant_bytes(out["data"])
        elif call_id in (CALL_KERB_DECRYPT_AP_REPLY, CALL_KERB_COMPUTE_TGS_CHECKSUM,
                         CALL_KERB_BUILD_ENCRYPTED_AUTH_DATA):
            w.align(4)
            _wr_asn1_inline(w, out["pdu"], out["data"])
            w.conformant_bytes(out["data"])
        elif call_id == CALL_KERB_UNPACK_KDC_REPLY_BODY:
            w.u32(out["error"])
            _wr_asn1_inline(w, out["pdu"], out["data"])
            w.conformant_bytes(out["data"])
        elif call_id == CALL_KERB_PACK_AP_REPLY:
            w.u32(len(out["data"]))
            w.ref()
            w.conformant_bytes(out["data"])
    return typeser_wrap(w.b)


def encode_ntlm_reply(call_id, status, version=0):
    """NtlmCredIsoRemoteOutput: versión, o la respuesta vacía de una llamada no soportada
    (Nexo no envía credenciales NTLM suplementarias)."""
    w = NdrWriter()
    w.ref()
    w.u16(call_id)
    w.u32(status)
    w.u16(call_id)
    if call_id == CALL_NTLM_NEGOTIATE_VERSION:
        w.u32(version)
    elif call_id == CALL_NTLM_LM20_GET_NTLM3_CHALLENGE_RESPONSE:
        w.u16(0)           # Ntlm3ResponseLength
        w.u32(0)           # Ntlm3Response (nulo)
        w.b += b"\0" * (24 + 16 + 8)
    elif call_id == CALL_NTLM_CALCULATE_NT_RESPONSE:
        w.b += b"\0" * 24
    elif call_id == CALL_NTLM_CALCULATE_USER_SESSION_KEY_NT:
        w.b += b"\0" * 16
    elif call_id == CALL_NTLM_COMPARE_CREDENTIALS:
        w.u32(0)
        w.u32(0)
        w.u32(0)
    return typeser_wrap(w.b)


# --- criptografía Kerberos (minikerberos) ----------------------------------------------

def _krb():
    from minikerberos.protocol import encryption as E
    return E


def _key(k):
    if not k or not k.get("value"):
        raise ValueError("clave vacía")
    E = _krb()
    return E.Key(k["etype"], k["value"])


def _encrypt(k, usage, plain):
    E = _krb()
    key = _key(k) if isinstance(k, dict) else k
    return E._enctype_table[key.enctype].encrypt(key, usage, plain, None)


def _decrypt(k, usage, cipher):
    E = _krb()
    key = _key(k) if isinstance(k, dict) else k
    return E._enctype_table[key.enctype].decrypt(key, usage, cipher)


def _checksum(key, usage, cksumtype, data):
    import hashlib
    if cksumtype == 7:      # rsa-md5, sin clave: Windows lo pide para el cuerpo del TGS-REQ
        return hashlib.md5(data).digest()
    if cksumtype == 14:     # rsa-md5 también en algunos KDC antiguos (sha1 sin clave = 14)
        return hashlib.sha1(data).digest()
    E = _krb()
    return E._checksum_table[cksumtype].checksum(key, usage, data)


def _filetime(dt):
    return int((dt.timestamp() + FILETIME_UNIX_OFFSET) * 10_000_000)


def _encrypted_data_der(etype, cipher):
    from minikerberos.protocol.asn1_structs import EncryptedData
    return EncryptedData({"etype": etype, "cipher": cipher}).dump()


def _cipher_of(asn1_der):
    from minikerberos.protocol.asn1_structs import EncryptedData
    return EncryptedData.load(asn1_der).native["cipher"]


def handle_kerb_call(call_id, a):
    """Ejecuta una llamada Kerberos de MS-RDPEAR → (status, out) para encode_kerb_reply."""
    from minikerberos.protocol import asn1_structs as K
    if call_id == CALL_KERB_NEGOTIATE_VERSION:
        return STATUS_SUCCESS, {"version": 0}

    if call_id == CALL_KERB_CREATE_AP_REQ_AUTHENTICATOR:
        now = datetime.datetime.now(datetime.timezone.utc)
        auth = {
            "authenticator-vno": 5,
            "crealm": a["realm"]["text"],
            "cname": {"name-type": a["cname"]["type"], "name-string": a["cname"]["names"]},
            "cusec": now.microsecond,
            "ctime": now.replace(microsecond=0),
        }
        gss = a.get("gss_checksum")
        if gss and gss.get("data"):
            auth["cksum"] = K.Checksum.load(gss["data"]).native
        if a.get("subkey") and a["subkey"].get("value"):
            auth["subkey"] = {"keytype": a["subkey"]["etype"], "keyvalue": a["subkey"]["value"]}
        if a.get("seq"):
            auth["seq-number"] = a["seq"]
        ad = a.get("authdata")
        if ad and ad.get("data"):
            items = K.AuthorizationData.load(ad["data"]).native
            if items:
                auth["authorization-data"] = items
        plain = K.Authenticator(auth).dump()
        cipher = _encrypt(a["key"], a["key_usage"], plain)
        pdu = 6 if (gss and gss.get("pdu") == 8) else 7
        return STATUS_SUCCESS, {"time": _filetime(now), "pdu": pdu, "error": 0,
                                "data": _encrypted_data_der(a["key"]["etype"], cipher)}

    if call_id == CALL_KERB_DECRYPT_AP_REPLY:
        plain = _decrypt(a["key"], KU_AP_REP_ENCPART, _cipher_of(a["reply"]["data"]))
        return STATUS_SUCCESS, {"pdu": 0x31, "data": plain}

    if call_id == CALL_KERB_UNPACK_KDC_REPLY_BODY:
        if a.get("strengthen"):
            return ERROR_INVALID_DATA, {"error": 0, "pdu": a["pdu"], "data": b""}
        try:
            plain = _decrypt(a["key"], a["key_usage"], _cipher_of(a["enc"]["data"]))
            return STATUS_SUCCESS, {"error": 0, "pdu": a["pdu"], "data": plain}
        except Exception:  # noqa: BLE001 — se informa como error Kerberos de integridad
            return STATUS_SUCCESS, {"error": 31, "pdu": a["pdu"], "data": b""}

    if call_id == CALL_KERB_COMPUTE_TGS_CHECKSUM:
        key = _key(a["key"]) if a["cksumtype"] not in (7, 14) else None
        cks = _checksum(key, 6, a["cksumtype"], a["body"]["data"])
        der = K.Checksum({"cksumtype": a["cksumtype"], "checksum": cks}).dump()
        return STATUS_SUCCESS, {"pdu": 8, "data": der}

    if call_id == CALL_KERB_BUILD_ENCRYPTED_AUTH_DATA:
        cipher = _encrypt(a["key"], a["key_usage"], a["plain"]["data"])
        return STATUS_SUCCESS, {"pdu": 6, "data": _encrypted_data_der(a["key"]["etype"], cipher)}

    if call_id == CALL_KERB_PACK_AP_REPLY:
        cipher = _encrypt(a["key"], KU_AP_REP_ENCPART, a["body"]["data"])
        rep = K.AP_REP({"pvno": 5, "msg-type": 15,
                        "enc-part": {"etype": a["key"]["etype"], "cipher": cipher}}).dump()
        return STATUS_SUCCESS, {"data": rep}

    return None, None


def process_ear_payload(package, buffer):
    """Buffer de un TSRemoteGuardInnerPacket → buffer de respuesta (misma cabecera de 16)."""
    obj = typeser_unwrap(buffer[16:])
    header = b"\x01" + b"\0" * 15
    if package == PKG_KERBEROS:
        call_id, args = decode_kerb_call(obj)
        try:
            status, out = handle_kerb_call(call_id, args)
        except Exception as e:  # noqa: BLE001
            log.warning("RDPEAR 0x%x falló: %r", call_id, e)
            status, out = ERROR_INVALID_DATA, None
        log.debug("RDPEAR Kerberos 0x%x → status 0x%x", call_id, status or 0)
        if status is None:
            return header + encode_kerb_reply(call_id, STATUS_NOT_SUPPORTED)
        if out is None:
            return header + encode_kerb_reply(call_id, status)
        return header + encode_kerb_reply(call_id, status, out)
    if package == PKG_NTLM:
        call_id = decode_ntlm_call_id(obj)
        status = STATUS_SUCCESS if call_id == CALL_NTLM_NEGOTIATE_VERSION else STATUS_NOT_SUPPORTED
        log.debug("RDPEAR NTLM 0x%x → status 0x%x", call_id, status)
        return header + encode_ntlm_reply(call_id, status)
    raise ValueError("paquete de seguridad desconocido en RDPEAR")


class InnerPacket(core.Sequence):
    _fields = [
        ("packageName", core.OctetString, {"explicit": 1}),
        ("buffer", core.OctetString, {"explicit": 2}),
        ("extension", core.Any, {"explicit": 3, "optional": True}),
    ]


# --- GSS-API Kerberos (RFC 4121) --------------------------------------------------------

def _rotate_left(data, n):
    if not data:
        return data
    n %= len(data)
    return data[n:] + data[:n]


class GssContext:
    """Contexto Kerberos del lado iniciador tras el AP-REQ/AP-REP, con números de secuencia
    que continúan de CredSSP a MS-RDPEAR (igual que hace Windows)."""

    def __init__(self, key, acceptor_subkey, send_seq):
        self.key = key
        self.acceptor_subkey = acceptor_subkey
        self.send_seq = send_seq

    def wrap(self, data):
        flags = FLAG_SEALED | (FLAG_ACCEPTOR_SUBKEY if self.acceptor_subkey else 0)
        hdr0 = struct.pack(">HBBHHQ", 0x0504, flags, 0xFF, 0, 0, self.send_seq)
        self.send_seq += 1
        ct = _encrypt(self.key, KU_INITIATOR_SEAL, data + hdr0)
        rrc = 28  # como SSPI: cabecera cifrada (16) + HMAC (12) delante
        rot = ct[-rrc:] + ct[:-rrc]
        return hdr0[:6] + struct.pack(">H", rrc) + hdr0[8:] + rot

    def unwrap(self, token):
        if len(token) < 16 or token[:2] != b"\x05\x04":
            raise RcgError("Token GSS inválido del servidor")
        flags = token[2]
        ec, rrc = struct.unpack(">HH", token[4:8])
        body = _rotate_left(token[16:], rrc)
        if not flags & FLAG_SEALED:
            raise RcgError("El servidor envió un mensaje sin cifrar")
        plain = _decrypt(self.key, KU_ACCEPTOR_SEAL, body)
        plain = plain[:-16]
        return plain[:len(plain) - ec] if ec else plain

    def mic(self, data):
        flags = FLAG_ACCEPTOR_SUBKEY if self.acceptor_subkey else 0
        hdr = struct.pack(">HB5sQ", 0x0404, flags, b"\xff" * 5, self.send_seq)
        self.send_seq += 1
        E = _krb()
        cks = E._checksum_table[_cksum_for(self.key.enctype)].checksum(
            self.key, KU_INITIATOR_SIGN, data + hdr)
        return hdr + cks


def _cksum_for(enctype):
    return {17: 15, 18: 16, 23: -138}.get(enctype, 16)


# --- tickets ------------------------------------------------------------------------------

def realm_for(user, domain, host):
    """Dominio Kerberos a partir de usuario@dominio, del campo dominio o del FQDN del host."""
    if user and "@" in user:
        return user.rsplit("@", 1)[1].upper()
    if domain and "." in domain:
        return domain.upper()
    if host and "." in host and not _is_ip(host):
        return host.split(".", 1)[1].upper()
    return ""


def bare_user(user):
    if not user:
        return ""
    if "@" in user:
        return user.rsplit("@", 1)[0]
    if "\\" in user:
        return user.split("\\", 1)[1]
    return user


def _is_ip(text):
    import ipaddress
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def default_ccache():
    env = os.environ.get("KRB5CCNAME", "")
    if env.startswith("FILE:"):
        env = env[5:]
    if env and ":" not in env and os.path.exists(env):
        return env
    path = "/tmp/krb5cc_%d" % os.getuid()
    return path if os.path.exists(path) else None


async def _tgs_req(kc, sname, realm, options, etypes=(18, 17)):
    """TGS-REQ con las opciones indicadas, usando el TGT de kc. → (TGS-REP nativo, enc-part)."""
    from minikerberos.protocol import asn1_structs as K
    from minikerberos.protocol.constants import NAME_TYPE, PaDataType
    from minikerberos.protocol.encryption import _checksum_table
    now = datetime.datetime.now(datetime.timezone.utc)
    body = K.KDC_REQ_BODY({
        "kdc-options": K.KDCOptions(set(options)),
        "realm": realm,
        "sname": K.PrincipalName({"name-type": NAME_TYPE.SRV_INST.value, "name-string": sname}),
        "till": (now + datetime.timedelta(days=1)).replace(microsecond=0),
        "nonce": secrets.randbits(31),
        "etype": list(etypes),
    })
    skey = kc.kerberos_session_key
    auth = {
        "authenticator-vno": 5,
        "crealm": kc.kerberos_TGT["crealm"],
        "cname": kc.kerberos_TGT["cname"],
        "cusec": now.microsecond,
        "ctime": now.replace(microsecond=0),
    }
    ct = _cksum_for(skey.enctype)
    auth["cksum"] = {"cksumtype": ct,
                     "checksum": _checksum_table[ct].checksum(skey, 6, body.dump())}
    enc_auth = _encrypt(skey, 7, K.Authenticator(auth).dump())
    ap_req = K.AP_REQ({
        "pvno": 5, "msg-type": 14, "ap-options": K.APOptions(set()),
        "ticket": K.Ticket(kc.kerberos_TGT["ticket"]),
        "authenticator": {"etype": skey.enctype, "cipher": enc_auth},
    })
    req = K.TGS_REQ({"pvno": 5, "msg-type": 12,
                     "padata": [{"padata-type": PaDataType.TGS_REQ.value,
                                 "padata-value": ap_req.dump()}],
                     "req-body": body})
    rep = await kc.ksoc.sendrecv(req.dump())
    if rep.name == "KRB_ERROR":
        raise _krb_error(rep, "/".join(sname))
    tgs = rep.native
    enc = K.EncTGSRepPart.load(_decrypt(skey, 8, tgs["enc-part"]["cipher"])).native
    return tgs, enc


def _krb_error(rep, what=""):
    """KRB-ERROR (objeto asn1, dict nativo o código) → RcgError con texto entendible."""
    if isinstance(rep, int):
        code = rep
    else:
        native = rep if isinstance(rep, dict) else rep.native
        code = native.get("error-code")
    texts = {
        6: "El usuario no existe en el dominio.",
        7: "El servidor %s no está registrado en el dominio (revisa el nombre del equipo; "
           "debe ser el nombre completo, no la IP)." % what,
        14: "El dominio no admite el cifrado pedido.",
        18: "La cuenta está deshabilitada o bloqueada.",
        23: "La contraseña del dominio venció.",
        24: "Contraseña del dominio incorrecta.",
        25: "El dominio pide preautenticación y falló (¿contraseña incorrecta?).",
        37: "El reloj de este equipo está desfasado con el del dominio (más de 5 minutos).",
        13: "El TGT no es reenviable: vuelve a obtenerlo con «kinit -f» o guarda la "
            "contraseña del dominio en el host.",
    }
    return RcgError(texts.get(code, "Error Kerberos %s%s" % (code, (" (%s)" % what) if what else "")))


def _krb_cred(tgs, enc):
    """KRB-CRED sin cifrar (etype 0) con un ticket, como krb5_fwd_tgt_creds sin claves."""
    from minikerberos.protocol import asn1_structs as K
    now = datetime.datetime.now(datetime.timezone.utc)
    info = {"key": enc["key"], "prealm": tgs["crealm"], "pname": tgs["cname"],
            "flags": enc["flags"], "authtime": enc["authtime"], "endtime": enc["endtime"],
            "srealm": enc["srealm"], "sname": enc["sname"]}
    if enc.get("starttime"):
        info["starttime"] = enc["starttime"]
    if enc.get("renew-till"):
        info["renew-till"] = enc["renew-till"]
    part = K.EncKrbCredPart({"ticket-info": [info], "timestamp": now.replace(microsecond=0),
                             "usec": now.microsecond}).dump()
    return K.KRB_CRED({"pvno": 5, "msg-type": 22, "tickets": [tgs["ticket"]],
                       "enc-part": {"etype": 0, "cipher": part}}).dump()


async def get_tickets(user, realm, kdc, server, password=None, ccache=None):
    """Obtiene lo necesario para conectar. server = nombre completo del equipo destino.

    Devuelve dict: termsrv=(tgs, enc) para CredSSP, ticket_logon=bytes (KERB_TICKET_LOGON)
    y cname/crealm."""
    from minikerberos.aioclient import AIOKerberosClient
    from minikerberos.common.creds import KerberosCredential
    from minikerberos.common.target import KerberosTarget
    from minikerberos.protocol import asn1_structs as K
    from minikerberos.protocol.errors import KerberosError

    cred = KerberosCredential()
    cred.username = bare_user(user)
    cred.domain = realm
    if password:
        cred.password = password
    elif ccache:
        from minikerberos.common.ccache import CCACHE
        cred.ccache = CCACHE.from_file(ccache)
    else:
        raise RcgError("No hay contraseña del dominio guardada ni un ticket de «kinit».")
    if cred.ccache is None:
        from minikerberos.common.ccache import CCACHE
        cred.ccache = CCACHE()
    try:
        kdc_ip = socket.gethostbyname(kdc)
    except OSError:
        raise RcgError("No se pudo resolver el controlador de dominio «%s». Escribe su nombre "
                       "o IP en «Controlador de dominio» (pestaña RDP del host)." % kdc) from None
    kc = AIOKerberosClient(cred, KerberosTarget(kdc_ip, timeout=8))
    try:
        if password:
            await kc.get_TGT(kdcopts=["forwardable", "renewable", "proxiable"])
        else:
            ok, err = kc.tgt_from_ccache(realm)
            if err is not None:
                raise RcgError("El caché de «kinit» no tiene un TGT de %s." % realm)
        spn_host = server.lower()
        tgs_ts, enc_ts = await _tgs_req(kc, ["TERMSRV", spn_host], realm,
                                        ["forwardable", "renewable", "canonicalize"])
        tgs_host, _ = await _tgs_req(kc, ["HOST", spn_host], realm,
                                     ["forwardable", "renewable", "canonicalize"])
        fwd, enc_fwd = await _tgs_req(kc, ["krbtgt", realm], realm,
                                      ["forwardable", "forwarded", "renewable"])
    except KerberosError as e:
        raise _krb_error(e.krb_err_msg) from None
    except (OSError, ConnectionError) as e:
        raise RcgError("No se pudo contactar al controlador de dominio %s (%s)." % (kdc, e)) from None
    service_ticket = K.Ticket(tgs_host["ticket"]).dump()
    tgt_cred = _krb_cred(fwd, enc_fwd)
    logon = struct.pack("<IIIIQQ", KERB_TICKET_LOGON, KERB_LOGON_FLAG_REDIRECTED,
                        len(service_ticket), len(tgt_cred), 0x20, 0x20 + len(service_ticket))
    logon += service_ticket + tgt_cred
    return {"termsrv": (tgs_ts, enc_ts), "ticket_logon": logon,
            "crealm": tgs_ts["crealm"], "cname": tgs_ts["cname"]}


# --- CredSSP con Remote Credential Guard ------------------------------------------------

class RemoteGuardAuth:
    """Sustituto del CredSSP de asyauth para aardwolf (RDPConnection.authapi)."""

    def __init__(self, tickets):
        self.t = tickets
        self.gss = None
        self.nonce = os.urandom(32)
        self.version = 6
        self.state = 0
        self.pubkey = None
        self.mech_types_der = None
        self._session_key = None
        self._subkey = None
        self._seq = secrets.randbits(31)

    # aardwolf solo llama a authenticate(); el resto existe por compatibilidad.
    def get_extra_info(self):
        return None

    @staticmethod
    def _pubkey(certdata):
        from asn1crypto.x509 import Certificate
        pk = Certificate.load(certdata)["tbs_certificate"]["subject_public_key_info"]["public_key"].contents
        return pk[1:] if pk[:1] == b"\0" else pk

    def _ap_req(self):
        from minikerberos.protocol import asn1_structs as K
        from minikerberos.protocol.encryption import Key
        tgs, enc = self.t["termsrv"]
        self._session_key = Key(enc["key"]["keytype"], enc["key"]["keyvalue"])
        size = 32 if self._session_key.enctype == 18 else 16
        self._subkey = Key(self._session_key.enctype, os.urandom(size))
        now = datetime.datetime.now(datetime.timezone.utc)
        flags = GSS_MUTUAL | GSS_REPLAY | GSS_SEQUENCE | GSS_CONF | GSS_INTEG
        gss_cksum = struct.pack("<I", 16) + b"\0" * 16 + struct.pack("<I", flags)
        auth = {
            "authenticator-vno": 5, "crealm": tgs["crealm"], "cname": tgs["cname"],
            "cksum": {"cksumtype": 0x8003, "checksum": gss_cksum},
            "cusec": now.microsecond, "ctime": now.replace(microsecond=0),
            "subkey": {"keytype": self._subkey.enctype, "keyvalue": self._subkey.contents},
            "seq-number": self._seq,
        }
        enc_auth = _encrypt(self._session_key, KU_AP_REQ_AUTH, K.Authenticator(auth).dump())
        ap_req = K.AP_REQ({
            "pvno": 5, "msg-type": 14, "ap-options": K.APOptions({"mutual-required"}),
            "ticket": K.Ticket(tgs["ticket"]),
            "authenticator": {"etype": self._session_key.enctype, "cipher": enc_auth},
        }).dump()
        inner = KRB5_OID_DER + b"\x01\x00" + ap_req
        return b"\x60" + _der_len(len(inner)) + inner

    def _process_ap_rep(self, token):
        from minikerberos.protocol import asn1_structs as K
        from minikerberos.protocol.encryption import Key
        data = token
        if data[:1] == b"\x60":
            data = _strip_gss_header(data)
            if data[:2] == b"\x03\x00":
                err = K.KRB_ERROR.load(data[2:])
                raise _krb_error(err, "TERMSRV")
            data = data[2:]
        rep = K.AP_REP.load(data).native
        part = K.EncAPRepPart.load(_decrypt(self._session_key, KU_AP_REP_ENCPART,
                                            rep["enc-part"]["cipher"])).native
        acceptor = part.get("subkey")
        if acceptor:
            key = Key(acceptor["keytype"], acceptor["keyvalue"])
        else:
            key = self._subkey
        self.gss = GssContext(key, bool(acceptor), self._seq)

    async def authenticate(self, token, flags=None, certificate=None, spn=None, **kwargs):
        try:
            return self._step(token, certificate), self.state < 4, None
        except RcgError as e:
            return None, None, e
        except Exception as e:  # noqa: BLE001
            return None, None, RcgError("CredSSP (Remote Credential Guard): %s" % e)

    def _step(self, token, certificate):
        from asyauth.protocols.credssp.messages.asn1_structs import (
            NegoData, NegoDatas, TSCredentials, TSRemoteGuardCreds, TSRemoteGuardPackageCred,
            TSRequest)
        from asyauth.protocols.spnego.messages.asn1_structs import (
            GSSAPI, MechTypes, NegotiationToken, NegTokenInit2, NegTokenResp)
        if self.pubkey is None and certificate is not None:
            self.pubkey = self._pubkey(certificate)

        if self.state == 0:
            mech_types = MechTypes([OID_MSKRB5, OID_KRB5])
            self.mech_types_der = mech_types.dump()
            init = NegTokenInit2({"mechTypes": mech_types, "mechToken": self._ap_req()})
            spnego = GSSAPI({"type": OID_SPNEGO,
                             "value": NegotiationToken({"negTokenInit": init})}).dump()
            self.state = 1
            return TSRequest({"version": self.version,
                              "negoTokens": NegoDatas([NegoData({"negoToken": spnego})])}).dump()

        req = TSRequest.load(token).native
        if req.get("errorCode"):
            raise RcgError(_credssp_error(req["errorCode"]))
        if req.get("version") and req["version"] < self.version:
            self.version = req["version"]

        if self.state == 1:
            toks = req.get("negoTokens") or []
            if not toks:
                raise RcgError("El servidor no respondió al Kerberos de CredSSP.")
            resp = NegotiationToken.load(toks[0]["negoToken"]).native
            if resp.get("negState") == "reject":
                raise RcgError("El servidor rechazó la autenticación Kerberos.")
            if not resp.get("responseToken"):
                raise RcgError("El servidor no devolvió AP-REP (¿falta autenticación mutua?).")
            self._process_ap_rep(resp["responseToken"])
            out = {"version": self.version}
            if resp.get("mechListMIC"):
                mic = self.gss.mic(self.mech_types_der)
                nt = NegotiationToken({"negTokenResp": NegTokenResp({"mechListMIC": mic})}).dump()
                out["negoTokens"] = NegoDatas([NegoData({"negoToken": nt})])
            import hashlib
            h = hashlib.sha256(b"CredSSP Client-To-Server Binding Hash\x00" + self.nonce + self.pubkey)
            out["pubKeyAuth"] = self.gss.wrap(h.digest())
            out["clientNonce"] = self.nonce
            self.state = 2
            return TSRequest(out).dump()

        if self.state == 2:
            if not req.get("pubKeyAuth"):
                raise RcgError("El servidor no devolvió su prueba de clave pública.")
            import hashlib
            got = self.gss.unwrap(req["pubKeyAuth"])
            want = hashlib.sha256(b"CredSSP Server-To-Client Binding Hash\x00" + self.nonce
                                  + self.pubkey).digest()
            if got != want:
                raise RcgError("La prueba del servidor no coincide (posible intermediario).")
            logon = TSRemoteGuardPackageCred({"packageName": PKG_KERBEROS,
                                              "credBuffer": self.t["ticket_logon"]})
            creds = TSCredentials({"credType": TS_CREDS_REMOTE_GUARD,
                                   "credentials": TSRemoteGuardCreds({"logonCred": logon}).dump()})
            self.state = 4
            return TSRequest({"version": self.version,
                              "authInfo": self.gss.wrap(creds.dump())}).dump()
        raise RcgError("Mensaje CredSSP inesperado.")


def _der_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _strip_gss_header(data):
    """Token GSS independiente del mecanismo (0x60 len OID ...) → resto tras el OID."""
    i = 1
    if data[i] & 0x80:
        i += 1 + (data[i] & 0x7F)
    else:
        i += 1
    if data[i] != 0x06:
        raise RcgError("Token GSS mal formado")
    olen = data[i + 1]
    return data[i + 2 + olen:]


def _credssp_error(code):
    code &= 0xFFFFFFFF
    known = {
        0xC000006D: "El servidor rechazó la identidad (STATUS_LOGON_FAILURE).",
        0xC00000BB: "El servidor no admite Remote Credential Guard (STATUS_NOT_SUPPORTED). "
                    "Revisa que sea Windows 10 1607 / Server 2016 o superior y que la directiva "
                    "lo permita (DisableRestrictedAdmin = 0).",
        0xC0000022: "Acceso denegado por el servidor.",
        0x80090302: "El servidor no admite esta forma de autenticación.",
        0x8009030C: "El servidor rechazó el inicio de sesión.",
    }
    return known.get(code, "El servidor devolvió el error CredSSP 0x%08X." % code)


# --- canal MS-RDPEAR ----------------------------------------------------------------------

def ear_frame(payload):
    return struct.pack("<IIIIQ", EAR_MAGIC, len(payload), 0, 0, 0) + payload


def ear_parse(data):
    if len(data) < 24:
        raise ValueError("mensaje RDPEAR corto")
    magic, length, version = struct.unpack("<III", data[:12])
    if magic != EAR_MAGIC or version != 0:
        raise ValueError("cabecera RDPEAR inválida")
    body = data[24:24 + length]
    if len(body) < length:
        raise ValueError("mensaje RDPEAR truncado")
    return body


def ear_respond(gss, data):
    """Mensaje cifrado del servidor → respuesta cifrada lista para enviar."""
    plain = gss.unwrap(ear_parse(data))
    pkt = InnerPacket.load(plain).native
    resp = process_ear_payload(pkt["packageName"], pkt["buffer"])
    out = InnerPacket({"packageName": pkt["packageName"], "buffer": resp}).dump()
    return ear_frame(gss.wrap(out))


def make_channel(auth):
    """Canal dinámico de aardwolf que atiende MS-RDPEAR con el contexto GSS de auth."""
    from aardwolf.extensions.RDPEDYC.vchannels import VirtualChannelBase

    class RdpearChannel(VirtualChannelBase):
        def __init__(self):
            VirtualChannelBase.__init__(self, RDPEAR_CHANNEL)

        async def channel_data_in(self, data):
            if auth.gss is None:
                return
            try:
                reply = ear_respond(auth.gss, data)
            except Exception as e:  # noqa: BLE001 — un mensaje que no entendemos no tumba la sesión
                log.warning("RDPEAR: mensaje descartado: %r", e)
                return
            await self.channel_data_out(reply)

        def __deepcopy__(self, memo):
            return self

    return RdpearChannel()
