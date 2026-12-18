"""Usuarios y permisos. Las claves se guardan como hash scrypt (nunca en texto plano)."""
import hashlib
import hmac
import secrets
from dataclasses import dataclass, field

import db

PERMISOS = ["uo_alt", "uo_mod", "uo_bor", "uo_rep", "uo_rec", "uo_ccal", "uo_his", "ua_alt", "ua_mod", "ua_bor",
            "uc_alt", "uc_mod", "uc_bor", "ut_mar", "ut_mod", "ut_dep", "ut_loc", "uh_per", "uh_p", "uh_arch",
            "u_horas", "u_recorrida", "u_cobros"]


def hash_clave(clave):
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${sal.hex()}${h.hex()}"


def verificar_clave(clave, guardado):
    try:
        _, n, r, p, sal, h = guardado.split("$")
        calc = hashlib.scrypt(clave.encode("utf-8"), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(calc.hex(), h)
    except (ValueError, AttributeError):
        return False


@dataclass
class Sesion:
    usuario: str
    nombre: str = ""
    permisos: dict = field(default_factory=dict)

    def puede(self, permiso):
        return bool(self.permisos.get(permiso))


def hay_usuarios():
    return db.uno("SELECT count(*) AS n FROM usuarios WHERE activo")["n"] > 0


def crear_usuario(usuario, clave, nombre="", todos_los_permisos=False):
    cols = ["usuario", "clave_hash", "nusuario"] + PERMISOS
    # Como en FoxPro (PICTURE "!"), usuario y clave se comparan en mayúsculas.
    vals = [usuario.strip().upper(), hash_clave(clave.strip().upper()), nombre]
    vals += [({"uo_rec": 3, "uh_p": 2}.get(p, True)) if todos_los_permisos else None for p in PERMISOS]
    db.ejecutar(f"INSERT INTO usuarios ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})", vals)


def ingresar(usuario, clave):
    fila = db.uno("SELECT * FROM usuarios WHERE usuario = %s AND activo", (usuario.strip().upper(),))
    if not fila or not verificar_clave(clave.strip().upper(), fila["clave_hash"]):
        return None
    return Sesion(fila["usuario"], fila.get("nusuario") or "", {p: fila.get(p) for p in PERMISOS})


def cambiar_clave(usuario, clave):
    return db.ejecutar("UPDATE usuarios SET clave_hash = %s WHERE usuario = %s",
                       (hash_clave(clave.strip().upper()), usuario.strip().upper()))


if __name__ == "__main__":
    # Uso: python seguridad.py USUARIO   -> pide la clave nueva sin mostrarla
    import getpass
    import sys
    if len(sys.argv) != 2:
        sys.exit("Uso: python seguridad.py USUARIO")
    nueva = getpass.getpass(f"Clave nueva para {sys.argv[1].upper()}: ")
    if nueva != getpass.getpass("Repetir: "):
        sys.exit("Las claves no coinciden.")
    if cambiar_clave(sys.argv[1], nueva):
        print("Clave cambiada.")
    elif not hay_usuarios() or not db.uno("SELECT 1 AS x FROM usuarios WHERE usuario = %s", (sys.argv[1].upper(),)):
        crear_usuario(sys.argv[1], nueva, todos_los_permisos=True)
        print("El usuario no existía: se creó con todos los permisos.")
