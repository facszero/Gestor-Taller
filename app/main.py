"""GESTOR · CLS Motores. Punto de entrada."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QApplication, QDialog, QInputDialog, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QVBoxLayout)

import modulos
import pantalla
import seguridad
from version import VERSION

TITULO = "GESTOR · CLS Motores"


class Login(QDialog):
    """Pantalla CLAVE original: usuario, clave y botones OK / Cancelar con imagen."""

    def __init__(self):
        super().__init__()
        self.sesion = None
        self.setWindowTitle(TITULO)
        self.ui = pantalla.cargar("clave", self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        self.usu = pantalla.hijo(self.ui, "xusu")
        self.pwd = pantalla.hijo(self.ui, "xpwd")
        self.pwd.setEchoMode(QLineEdit.Password)
        pantalla.hijo(self.ui, "mklave_1").clicked.connect(self.aceptar)
        pantalla.hijo(self.ui, "mklave_2").clicked.connect(self.reject)
        self.pwd.returnPressed.connect(self.aceptar)
        self.usu.returnPressed.connect(self.pwd.setFocus)

    def aceptar(self):
        s = seguridad.ingresar(self.usu.text(), self.pwd.text())
        if s is None:
            QMessageBox.warning(self, TITULO, "Usuario o clave incorrectos.")
            self.pwd.clear()
            self.usu.setFocus()
            return
        self.sesion = s
        self.accept()


def primer_usuario(parent=None):
    """Primera vez: la tabla de usuarios está vacía; se crea SUPERVISOR con todos los permisos."""
    QMessageBox.information(parent, TITULO, "No hay usuarios cargados.\nSe va a crear el usuario SUPERVISOR.")
    while True:
        c1, ok = QInputDialog.getText(parent, TITULO, "Clave para SUPERVISOR:", QLineEdit.Password)
        if not ok:
            return False
        c2, ok = QInputDialog.getText(parent, TITULO, "Repetir la clave:", QLineEdit.Password)
        if ok and c1 and c1 == c2:
            seguridad.crear_usuario("SUPERVISOR", c1, "SUPERVISOR", todos_los_permisos=True)
            return True
        QMessageBox.warning(parent, TITULO, "Las claves no coinciden.")


class VentanaPrincipal(QMainWindow):
    """Menú principal SEGUROS, tal cual, con el logo de CLS Motores y una barra de menú."""

    MODULOS = [("&Autos", "autos", "Ctrl+1"), ("&Clientes", "clientes", "Ctrl+2"),
               ("Ó&rdenes", "ordenes", "Ctrl+3"), ("&Listados", "listados", "Ctrl+4"),
               ("&Tablas", "tablas", "Ctrl+5")]

    def __init__(self, sesion):
        super().__init__()
        self.sesion = sesion
        self.setWindowTitle(f"{TITULO} {VERSION} — {sesion.usuario}")
        self.ui = pantalla.cargar("seguros")
        self.setCentralWidget(self.ui)
        self._logo()
        self._botones_texto()
        for i, (_, clave, _) in enumerate(self.MODULOS, start=1):
            pantalla.hijo(self.ui, f"main_{i}").clicked.connect(lambda _=False, c=clave: self.abrir(c))
        pantalla.hijo(self.ui, "main_1_2").clicked.connect(self.close)  # botón SALIDA
        self._menu()
        self.statusBar().showMessage(f"Usuario: {sesion.usuario}     ·     Versión {VERSION}")
        self.setFixedSize(self.sizeHint())

    def _logo(self):
        # El título "GESTOR" (72 pt) y el subtítulo se reemplazan por el logo, en la misma zona.
        for w in self.ui.findChildren(QLabel):
            if w.text() in ("GESTOR", "SISTEMA DE ORDENES DE TRABAJO"):
                w.hide()
        logo = QLabel(self.ui)
        pm = QPixmap(pantalla.recurso("cls_logo_negro.png"))
        logo.setPixmap(pm.scaledToHeight(170, Qt.SmoothTransformation))
        logo.setStyleSheet("background: black;")
        logo.adjustSize()
        logo.move((self.ui.width() - logo.width()) // 2 - 40, 4)
        logo.show()

    BOTONES = [("main_1", "Fichas de autos"), ("main_2", "Fichas de clientes"), ("main_3", "Órdenes"),
               ("main_4", "Listados"), ("main_5", "Tablas y parámetros"), ("main_1_2", "Salida")]

    def _botones_texto(self):
        """Los botones del menú eran imágenes con texto cian (o verde) sobre negro, pixeladas y
        difíciles de leer. Con el estilo moderno se dibujan como texto, en el mismo lugar y
        tamaño, con los colores del logo: negro, blanco y el rojo de CLS."""
        import tema
        if not tema.moderno():
            return
        from PySide6.QtGui import QFont
        fuente = QFont("Segoe UI")
        fuente.setStyleHint(QFont.SansSerif)
        fuente.setPointSize(9)
        fuente.setWeight(QFont.DemiBold)
        fuente.setLetterSpacing(QFont.AbsoluteSpacing, 0.4)
        for nombre, texto in self.BOTONES:
            b = pantalla.hijo(self.ui, nombre)
            b.setIcon(QIcon())
            b.setText(texto.upper())
            b.setFont(fuente)
            b.setCursor(Qt.PointingHandCursor)
            salida = nombre == "main_1_2"
            b.setStyleSheet(
                "QPushButton { background: %s; color: %s; border: 1px solid #1a1a1a; border-left: 4px solid #d0202e;"
                " border-radius: 3px; text-align: left; padding-left: 10px; }"
                "QPushButton:hover { background: #2a2a2a; color: white; border-left-color: #ff3b47; }"
                "QPushButton:focus { border: 1px solid #ff3b47; border-left: 4px solid #ff3b47; }"
                "QPushButton:pressed { background: #d0202e; color: white; }"
                % (("#ffffff", "#b3121f") if salida else ("#111111", "#f2f2f2")))

    def _menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&Archivo")
        m.addAction(QAction("Cambiar mi &clave…", self, triggered=self.cambiar_clave))
        m.addAction(QAction("&Usuarios…", self, triggered=lambda: __import__("usuarios").abrir(self, self.sesion)))
        m.addSeparator()
        salir = QAction("&Salir", self, shortcut=QKeySequence("Alt+F4"), triggered=self.close)
        m.addAction(salir)
        m = mb.addMenu("&Módulos")
        for texto, clave, atajo in self.MODULOS:
            m.addAction(QAction(texto, self, shortcut=QKeySequence(atajo),
                                triggered=lambda _=False, c=clave: self.abrir(c)))
        t = mb.addMenu("&Tablas")
        for texto, n, atajo in [("&Departamentos", "deptos", None), ("&Localidades", "localidades", None),
                                ("&Marcas", "marcas", None), ("M&odelos", "modelos", None),
                                ("&Recepcionistas", "recepcio", None), ("Re&clamos", "reclamos", None),
                                ("T&areas", "tareas", None), ("&Servicios", "servicios", None),
                                ("&Parámetros generales", "param", None)]:
            t.addAction(QAction(texto, self, triggered=lambda _=False, n=n: modulos.abrir_tabla(self, self.sesion, n)))
        t.addSeparator()
        t.addAction(QAction("Compañías y &valores hora", self, shortcut=QKeySequence("Ctrl+6"),
                            triggered=lambda: modulos.abrir_tabla(self, self.sesion, "companias")))
        m = mb.addMenu("A&yuda")
        m.addAction(QAction("&Acerca de", self, triggered=self.acerca))

    def abrir(self, modulo):
        if modulo == "autos":
            modulos.FichaAutos(self, self.sesion).exec()
        elif modulo == "clientes":
            modulos.FichaClientes(self, self.sesion).exec()
        elif modulo == "tablas":
            modulos.Tablas(self, self.sesion).exec()
        elif modulo == "ordenes":
            import ordenes
            ordenes.FichaOrdenes(self, self.sesion).exec()
        elif modulo == "listados":
            import listados
            listados.Listados(self, self.sesion).exec()
        else:
            QMessageBox.information(self, TITULO, f"El módulo «{modulo}» se agrega en las próximas etapas.")

    def cambiar_clave(self):
        actual, ok = QInputDialog.getText(self, TITULO, "Clave actual:", QLineEdit.Password)
        if not ok:
            return
        if seguridad.ingresar(self.sesion.usuario, actual) is None:
            QMessageBox.warning(self, TITULO, "La clave actual no es correcta.")
            return
        c1, ok = QInputDialog.getText(self, TITULO, "Clave nueva:", QLineEdit.Password)
        if not ok:
            return
        c2, ok = QInputDialog.getText(self, TITULO, "Repetir la clave nueva:", QLineEdit.Password)
        if not ok:
            return
        if c1 != c2 or len(c1.strip()) < 4:
            QMessageBox.warning(self, TITULO, "Las claves no coinciden o tienen menos de 4 caracteres.")
            return
        seguridad.cambiar_clave(self.sesion.usuario, c1)
        QMessageBox.information(self, TITULO, "Clave cambiada.")

    def acerca(self):
        QMessageBox.about(self, TITULO, f"GESTOR para CLS Motores — Alta Performance\nVersión {VERSION}\n\n"
                                        "Migración del sistema FoxPro a Python + PySide6 + PostgreSQL.")


def registro_errores():
    """Archivo donde quedan los errores inesperados: %LOCALAPPDATA%\\GESTOR\\errores.log."""
    import os
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".gestor")
    os.makedirs(os.path.join(base, "GESTOR"), exist_ok=True)
    return os.path.join(base, "GESTOR", "errores.log")


def _error_inesperado(tipo, valor, tb):
    """En el .exe no hay consola: sin esto, un error dentro de un botón no se veía y parecía que
    el botón no hacía nada. Ahora se muestra y queda anotado."""
    import datetime
    import traceback
    texto = "".join(traceback.format_exception(tipo, valor, tb))
    archivo = ""
    try:
        archivo = registro_errores()
        with open(archivo, "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n{texto}\n")
    except OSError:
        pass
    sys.__stderr__ and sys.__stderr__.write(texto)
    if QApplication.instance() is not None:
        QMessageBox.critical(QApplication.activeWindow(), TITULO,
                             f"Ocurrió un error y la operación no se completó:\n\n{valor}\n\n"
                             + (f"El detalle quedó en {archivo}" if archivo else ""))


def main():
    sys.excepthook = _error_inesperado
    app = QApplication(sys.argv)
    app.setApplicationName(TITULO)
    app.setWindowIcon(QIcon(pantalla.recurso("cls_logo_negro.png")))
    try:
        hay = seguridad.hay_usuarios()
    except Exception as e:  # sin conexión con la base: se explica en vez de cerrarse
        QMessageBox.critical(None, TITULO, "No se pudo conectar con la base de datos.\n\n"
                             f"{e}\n\nRevise que el servidor esté encendido y el archivo config.ini "
                             "(dsn = ... host=nombre o IP del servidor).")
        return 1
    if not hay and not primer_usuario():
        return 0
    login = Login()
    if login.exec() != QDialog.Accepted:
        return 0
    v = VentanaPrincipal(login.sesion)
    v.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
