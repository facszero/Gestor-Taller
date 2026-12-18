"""Etapa 6: pantalla USUARIOS (alta, permisos y cambio de clave).

Como en GESTOR, entra quien tiene el permiso «Permisos» (UH_PER). Con «solo cambia clave» (UH_P = 1)
solo se ve el propio usuario y solo se puede cambiar la clave; con «acceso total» (UH_P = 2) se
administran todos. La clave nunca se muestra: se escribe una nueva y se guarda su hash.
"""
from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton

import db
import pantalla
import seguridad
from ficha import TITULO, Ficha, mensaje

# Permisos que en GESTOR estaban fijos por nombre de usuario: se agregan al pie de la pantalla.
EXTRA = [("u_horas", "Control de horas"), ("u_recorrida", "Recorrida"), ("u_cobros", "Cobros")]


class FichaUsuarios(Ficha):
    def __init__(self, padre, sesion):
        self.solo_clave = (sesion.permisos.get("uh_p") or 0) < 2
        filtro, params = ("usuario = %s", (sesion.usuario,)) if self.solo_clave else (None, ())
        super().__init__(padre, sesion, "usuario", "usuarios", "usuario", "usuario", "Usuarios",
                         filtro=filtro, params=params,
                         busqueda=([("usuario", "Usuario"), ("nusuario", "Nombre")], "usuario"))
        self.setFixedSize(self.ui.size())
        if self.solo_clave:
            for col, w in self.campos.items():
                for x in (w if isinstance(w, list) else [w]):
                    x.setEnabled(False)
            self.boton_activo("main_3", False)
            self.boton_activo("main_5", False)
        self.clave.setFocus()

    # ---- pantalla
    def _vincular(self):
        # Los dos botones de opción bajo «Historia» son un resto de diseño (copian los de Permisos)
        # y no tienen campo propio: se desactivan para que no se confundan con UO_HIS.
        for n in ("uo_his_1_2", "uo_his_2"):
            w = self.ui.findChild(QRadioButton, n)
            if w is not None:
                w.setObjectName(f"_resto_{n}")
                w.setEnabled(False)
                w.hide()
        self.clave = self.ui.findChild(QLineEdit, "clave")
        self.clave.setObjectName("_clave")
        self.clave.setEchoMode(QLineEdit.Password)
        self.clave.setPlaceholderText("nueva clave")
        import tema
        if not tema.moderno():   # en la pantalla original la clave va sobre fondo azul oscuro
            self.clave.setStyleSheet(self.clave.styleSheet() + "color: white;")
        self.clave.textEdited.connect(lambda t: self.clave.setText(t.upper()) if t != t.upper() else None)
        # Fila de permisos nuevos al pie
        alto = self.ui.height()
        e = pantalla.escala_de(self.ui)   # la pantalla puede estar agrandada (v1.0.4)
        fuente = f"font: bold {max(8, round(8 * e * 2) / 2):g}pt 'Arial';"
        titulo = QLabel("ESPECIALES", self.ui)
        titulo.setStyleSheet(fuente + " background: transparent;")
        titulo.move(round(28 * e), alto + round(4 * e))
        for i, (col, texto) in enumerate(EXTRA):
            cb = QCheckBox(texto, self.ui)
            cb.setObjectName(f"{col}_1")
            cb.setStyleSheet(fuente)
            cb.move(round((110, 240, 340)[i] * e), alto + round(2 * e))
        self.ui.setFixedHeight(alto + round(26 * e))
        self.ui.resize(self.ui.width(), alto + round(26 * e))
        super()._vincular()

    def boton_activo(self, nombre, activo):
        b = self.ui.findChild(QPushButton, nombre)
        if b is not None:
            b.setEnabled(activo)

    def _botones(self):
        super()._botones()
        acciones = {"main_1": lambda: self.ir(0), "main_2": lambda: self.ir(self.pos - 1),
                    "main_3": self.alta, "main_4": self.grabar, "main_5": self.borrar,
                    "main_6": lambda: self.ir(self.pos + 1), "main_7": lambda: self.ir(len(self.pks) - 1),
                    "main_1_2": self.close}
        for n, f in acciones.items():
            self.boton(n, f)

    def al_mostrar(self):
        self.clave.clear()
        if "usuario" in self.campos:
            self.campos["usuario"].setReadOnly(not self.agregando)

    # ---- reglas
    def puede(self, accion):
        if self.solo_clave and accion in ("alta", "baja"):
            mensaje(self, "Su usuario solo puede cambiar su propia clave.", True)
            return False
        return True

    def validar(self, datos):
        nueva = self.clave.text().strip().upper()
        if self.solo_clave:
            # Solo la clave: se descarta cualquier otro cambio
            datos.clear()
            datos["usuario"] = self.registro.get("usuario")
            if not nueva:
                return "Escriba la clave nueva."
        usuario = (datos.get("usuario") or "").strip().upper()
        if not usuario:
            return "Falta el nombre de usuario."
        datos["usuario"] = usuario
        if self.agregando and not nueva:
            return "Escriba la clave del usuario nuevo."
        if nueva:
            if len(nueva) < 4:
                return "La clave debe tener al menos 4 caracteres."
            datos["clave_hash"] = seguridad.hash_clave(nueva)
        if self.agregando:
            datos.setdefault("activo", True)
        if not self.solo_clave and usuario == self.sesion.usuario and not datos.get("uh_per"):
            return "No puede quitarse a sí mismo el permiso de administrar usuarios."
        return None

    def grabar(self):
        super().grabar()
        if self.clave.text():
            self.clave.clear()

    def borrar(self):
        if self.registro.get("usuario") == self.sesion.usuario:
            mensaje(self, "No puede borrar el usuario con el que entró.", True)
            return
        otros = db.uno("SELECT count(*) AS n FROM usuarios WHERE uh_per AND uh_p = 2 AND usuario <> %s",
                       (self.registro.get("usuario"),))["n"]
        if otros == 0:
            mensaje(self, "Tiene que quedar al menos un usuario que administre usuarios.", True)
            return
        super().borrar()


def abrir(padre, sesion):
    if not sesion.puede("uh_per"):
        QMessageBox.warning(padre, TITULO, "No tiene permisos para ingresar.")
        return
    FichaUsuarios(padre, sesion).exec()
