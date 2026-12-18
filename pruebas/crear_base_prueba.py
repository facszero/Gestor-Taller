"""Crea (o vuelve a crear) la base de PRUEBA `gestor_prueba` con los catálogos del instalador.

    python pruebas\\crear_base_prueba.py CLAVE_DE_POSTGRES

No toca la base real `gestor` ni la clave de gestor_app. SUPERVISOR queda con clave SUPER.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app"))
import configurar  # noqa: E402

BASE = "gestor_prueba"


def main():
    if len(sys.argv) < 2:
        sys.exit("Uso: python crear_base_prueba.py CLAVE_DE_POSTGRES [archivo.dump]")
    superclave = sys.argv[1]
    dump = sys.argv[2] if len(sys.argv) > 2 else os.path.join(AQUI, "..", "instalador", "datos", "catalogos.dump")
    assert BASE != "gestor"
    bin_pg = configurar.buscar_postgres()
    if not bin_pg:
        sys.exit("No se encuentra PostgreSQL (o definir GESTOR_PG_BIN con la carpeta bin).")
    with configurar.conectar_super(superclave) as c:
        c.execute(f"DROP DATABASE IF EXISTS {BASE} WITH (FORCE)")
    configurar.crear_base(bin_pg, superclave, dump, base=BASE)
    configurar.poner_clave_supervisor(superclave, "super", base=BASE)
    print(f"Base {BASE} lista. Ahora: set PGPASSWORD=<clave de postgres> y python pruebas\\prueba_general.py")


if __name__ == "__main__":
    main()
