"""Arnés de pruebas para GESTOR CLS: PySide6 offscreen, diálogos modales con guion."""
import os, sys, traceback, datetime as dt
APP = os.environ.get("GESTOR_APP", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
sys.path.insert(0, APP)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("GESTOR_DSN", "host=localhost port=5432 dbname=gestor_prueba user=postgres")
SALIDA = os.environ.get("SALIDA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "salida"))
os.makedirs(SALIDA, exist_ok=True)
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QFileDialog, QInputDialog
from PySide6.QtPrintSupport import QPrintPreviewDialog, QPrintDialog, QPrinter
app = QApplication.instance() or QApplication(sys.argv)

MENSAJES = []      # (tipo, texto)
GUION = []         # [(predicado, accion)]
DIALOGOS = []      # nombres de clase ejecutados
PDFS = []
_n = [0]

def _msg(tipo, ret):
    def f(parent, title, text, *a, **k):
        MENSAJES.append((tipo, str(text)))
        return ret
    return staticmethod(f)
QMessageBox.warning = _msg("warning", QMessageBox.Ok)
QMessageBox.information = _msg("info", QMessageBox.Ok)
QMessageBox.critical = _msg("critical", QMessageBox.Ok)
QMessageBox.question = _msg("question", QMessageBox.Yes)
QMessageBox.about = _msg("about", None)

def guion(pred, accion):
    """pred: clase, nombre de clase o función(dlg). accion: función(dlg) -> código."""
    GUION.append((pred, accion))

def _coincide(pred, d):
    if isinstance(pred, str):
        return type(d).__name__ == pred
    if isinstance(pred, type):
        return isinstance(d, pred)
    return pred(d)

def pdf_salida(nombre):
    _n[0] += 1
    p = os.path.join(SALIDA, f"{_n[0]:03d}_{nombre}.pdf")
    PDFS.append(p)
    return p

def _exec(self):
    DIALOGOS.append(type(self).__name__)
    for i, (pred, acc) in enumerate(GUION):
        if _coincide(pred, self):
            GUION.pop(i)
            return acc(self)
    return _defecto(self)

def _defecto(d):
    n = type(d).__name__
    if isinstance(d, QPrintPreviewDialog):
        pr = QPrinter(QPrinter.HighResolution)
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(pdf_salida("vista_" + d.windowTitle().split("—")[-1].strip()))
        # mismo tamaño/orientación que pidió el reporte
        pr.setPageLayout(d.printer().pageLayout())
        d.paintRequested.emit(pr)
        return 1
    if isinstance(d, QPrintDialog):
        d.printer().setOutputFormat(QPrinter.PdfFormat)
        d.printer().setOutputFileName(pdf_salida("impresora"))
        return 1
    if n == "Parametros":
        import listados
        d.elegir(listados.VISTA)
        return d.result()
    if n == "Buscar":
        if d.grilla.rowCount():
            d.grilla.selectRow(0); d.aceptar()
        return d.result()
    return 0

QDialog.exec = _exec
QDialog.exec_ = _exec
QPrintPreviewDialog.exec = _exec
QPrintDialog.exec = _exec
GUARDAR = []
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (GUARDAR.pop(0) if GUARDAR else os.path.join(SALIDA, "x.xlsx"), ""))

# ---------------------------------------------------------------- registro de resultados
RES = []
def caso(nombre):
    def deco(f):
        def corre(*a, **k):
            MENSAJES.clear()
            try:
                r = f(*a, **k)
                RES.append((nombre, "OK", r or ""))
                print(f"  OK   {nombre}  {r or ''}")
            except AssertionError as e:
                RES.append((nombre, "FALLA", str(e)))
                print(f"  FALLA {nombre}: {e}  msgs={MENSAJES[-3:]}")
            except Exception as e:
                tb = traceback.format_exc(limit=6)
                RES.append((nombre, "ERROR", f"{type(e).__name__}: {e}"))
                print(f"  ERROR {nombre}: {type(e).__name__}: {e}\n{tb}")
            finally:
                GUION.clear()
        corre.__name__ = f.__name__
        return corre
    return deco

def ultimo_msg():
    return MENSAJES[-1][1] if MENSAJES else None

def sesion(usuario="SUPERVISOR", clave="super"):
    import seguridad
    return seguridad.ingresar(usuario, clave)
