"""Evaluador de expresiones FoxPro (las que usan los reportes .FRX y los SAY de las pantallas).

    e = compilar("ALLTRIM(ORDENES.SNIESTRO)+' '+STR(ca_numero,6)")
    e(Contexto(fila, variables))

Soporta operadores (+ - * / % ^ ** = == <> # != < > <= >= $ .AND. .OR. .NOT. !), constantes
.T./.F./{fechas}, alias.campo, m.variable y las funciones habituales (ver FUNCIONES).
Configuración como en GESTOR: SET DATE FRENCH, SET CENTURY ON.
"""
import datetime as dt
import decimal
import math
import re

_TOK = re.compile(r"""
    (?P<esp>\s+)
  | (?P<cad>"[^"]*"|'[^']*'|\[[^\]]*\])
  | (?P<fecha>\{[^}]*\})
  | (?P<num>\d+\.\d*|\.\d+|\d+)
  | (?P<log>\.(?:AND|OR|NOT|T|F|Y|N)\.)
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)
  | (?P<op>\*\*|==|<>|!=|<=|>=|[-+*/%^=<>#$!(),])
""", re.X | re.I)


class ErrorExpr(Exception):
    pass


def tokens(texto):
    pos, out = 0, []
    while pos < len(texto):
        m = _TOK.match(texto, pos)
        if not m:
            raise ErrorExpr(f"No entiendo '{texto[pos:pos + 10]}' en {texto!r}")
        pos = m.end()
        k = m.lastgroup
        if k == "esp":
            continue
        v = m.group(k)
        if k == "log":
            v = v.upper()
        elif k == "id" and v.upper() in ("AND", "OR", "NOT"):
            k, v = "log", f".{v.upper()}."   # FoxPro acepta AND/OR/NOT sin puntos
        out.append((k, v))
    out.append(("fin", None))
    return out


# ---------------------------------------------------------------- valores

def es_num(v):
    return isinstance(v, (int, float, decimal.Decimal)) and not isinstance(v, bool)


def a_float(v):
    if v is None:
        return 0.0
    if isinstance(v, bool):
        return float(v)
    return float(v)


def vacio(v):
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() == ""
    if isinstance(v, bool):
        return not v
    if es_num(v):
        return v == 0
    return False


def dtoc(d):
    if not d:
        return "  /  /    "
    return d.strftime("%d/%m/%Y")


def fox_str(n, largo=10, dec=0):
    largo, dec = int(largo), int(dec)
    q = decimal.Decimal(str(a_float(n)))
    for d in range(dec, -1, -1):
        txt = f"{q.quantize(decimal.Decimal(1).scaleb(-d), decimal.ROUND_HALF_UP):.{d}f}"
        if len(txt) <= largo:
            return txt.rjust(largo)
    return "*" * largo


def transform(v, picture=""):
    """TRANSFORM / PICTURE de FoxPro (lo usado en GESTOR: @Z, @B, @!, @J, 999,999.99, XXX)."""
    pic = (picture or "").strip().strip('"').strip("'")
    funcion, mascara = "", pic
    if pic.startswith("@"):
        funcion, _, mascara = pic[1:].partition(" ")
        funcion = funcion.upper()
    if v is None:
        v = "" if not mascara or not set(mascara) <= set("9#,.$*") else 0
    if isinstance(v, bool):
        return ".T." if v else ".F."
    if isinstance(v, (dt.date, dt.datetime)):
        return dtoc(v)
    if es_num(v):
        if "Z" in funcion and a_float(v) == 0:
            return " " * len(mascara) if mascara else ""
        if mascara and set(mascara) <= set("9#,.$*-"):
            dec = len(mascara.split(".")[1]) if "." in mascara else 0
            coma = "," in mascara
            s = f"{a_float(v):,.{dec}f}" if coma else f"{a_float(v):.{dec}f}"
            if len(s) > len(mascara):
                s = "*" * len(mascara)
            s = s.rjust(len(mascara))
        else:
            n = a_float(v)
            s = str(int(n)) if n == int(n) else f"{n:.2f}"
        if "B" in funcion:
            s = s.strip()
        return s
    s = str(v)
    if "!" in funcion:
        s = s.upper()
    if mascara and not funcion.startswith("R"):
        out = []
        for i, c in enumerate(mascara):
            ch = s[i] if i < len(s) else " "
            if c == "!":
                ch = ch.upper()
            elif c not in "X9#A!N":
                ch = c
            out.append(ch)
        s = "".join(out)
    return s


def _str_valor(v):
    if v is None:
        return ""
    if isinstance(v, (dt.date, dt.datetime)):
        return dtoc(v)
    return str(v)


def _mas(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return _str_valor(a) + _str_valor(b)
    if isinstance(a, dt.date) and es_num(b):
        return a + dt.timedelta(days=int(b))
    return _num_res(a_float(a) + a_float(b))


def _menos(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return _str_valor(a).rstrip() + _str_valor(b)
    if isinstance(a, dt.date) and isinstance(b, dt.date):
        return (a - b).days
    if isinstance(a, dt.date):
        return a - dt.timedelta(days=int(b or 0))
    return _num_res(a_float(a) - a_float(b))


def _num_res(x):
    return int(x) if isinstance(x, float) and x.is_integer() and abs(x) < 1e15 else x


def _cmp(a, b):
    if a is None and b is None:
        return 0
    if isinstance(a, str) or isinstance(b, str):
        a, b = _str_valor(a), _str_valor(b)
        # SET EXACT OFF: "ABC" = "A" es verdadero
        if len(b) < len(a):
            a = a[:len(b)] if b != "" else a
        return (a > b) - (a < b)
    if isinstance(a, dt.date) or isinstance(b, dt.date):
        a = a or dt.date.min
        b = b or dt.date.min
        return (a > b) - (a < b)
    if isinstance(a, bool) or isinstance(b, bool):
        return (bool(a) > bool(b)) - (bool(a) < bool(b))
    a, b = a_float(a), a_float(b)
    return (a > b) - (a < b)


def _igual_exacto(a, b):
    if isinstance(a, str) or isinstance(b, str):
        return _str_valor(a).rstrip() == _str_valor(b).rstrip()
    return _cmp(a, b) == 0


def _ctod(s):
    s = (s or "").strip()
    try:
        d, m, a = re.split(r"[/.-]", s)
        a = int(a)
        return dt.date(a + 2000 if a < 100 else a, int(m), int(d))
    except (ValueError, TypeError):
        return None


MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Setiembre", "Octubre",
         "Noviembre", "Diciembre"]
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _substr(s, i, n=None):
    s = _str_valor(s)
    i = int(i) - 1
    return s[i:] if n is None else s[i:i + int(n)]


def _round(n, d=0):
    q = decimal.Decimal(1).scaleb(-int(d))
    return _num_res(float(decimal.Decimal(str(a_float(n))).quantize(q, decimal.ROUND_HALF_UP)))


FUNCIONES = {
    "ALLTRIM": lambda s: _str_valor(s).strip(),
    "TRIM": lambda s: _str_valor(s).rstrip(), "RTRIM": lambda s: _str_valor(s).rstrip(),
    "LTRIM": lambda s: _str_valor(s).lstrip(),
    "UPPER": lambda s: _str_valor(s).upper(), "LOWER": lambda s: _str_valor(s).lower(),
    "PROPER": lambda s: _str_valor(s).title(),
    "STR": fox_str,
    "VAL": lambda s: _num_res(float(re.match(r"\s*-?[\d.]*", _str_valor(s)).group().strip() or 0)
                              if re.match(r"\s*-?\d", _str_valor(s) or "") else 0.0),
    "DTOC": lambda d, *a: d.strftime("%Y%m%d") if a and d else dtoc(d),
    "DTOS": lambda d: d.strftime("%Y%m%d") if d else " " * 8,
    "CTOD": _ctod,
    "DATE": lambda: dt.date.today(),
    "TIME": lambda *a: dt.datetime.now().strftime("%H:%M:%S"),
    "DATETIME": lambda: dt.datetime.now(),
    "YEAR": lambda d: d.year if d else 0, "MONTH": lambda d: d.month if d else 0,
    "DAY": lambda d: d.day if d else 0,
    "CMONTH": lambda d: MESES[d.month - 1] if d else "",
    "CDOW": lambda d: DIAS[d.weekday()] if d else "",
    "DOW": lambda d: (d.isoweekday() % 7) + 1 if d else 0,
    "SUBSTR": _substr,
    "LEFT": lambda s, n: _str_valor(s)[:int(n)],
    "RIGHT": lambda s, n: _str_valor(s)[-int(n):] if int(n) else "",
    "LEN": lambda s: len(_str_valor(s)),
    "AT": lambda b, s, *o: _str_valor(s).find(_str_valor(b)) + 1,
    "ATC": lambda b, s, *o: _str_valor(s).upper().find(_str_valor(b).upper()) + 1,
    "SPACE": lambda n: " " * int(n),
    "REPLICATE": lambda s, n: _str_valor(s) * int(n),
    "PADL": lambda s, n, c=" ": _str_valor(s).rjust(int(n), c)[-int(n):],
    "PADR": lambda s, n, c=" ": _str_valor(s).ljust(int(n), c)[:int(n)],
    "PADC": lambda s, n, c=" ": _str_valor(s).center(int(n), c)[:int(n)],
    "CHR": lambda n: chr(int(n)),
    "ASC": lambda s: ord(_str_valor(s)[:1] or "\0"),
    "EMPTY": vacio,
    "ISNULL": lambda v: v is None,
    "NVL": lambda a, b: b if a is None else a,
    "ROUND": _round,
    "INT": lambda n: int(a_float(n)),
    "ABS": lambda n: abs(a_float(n)),
    "MOD": lambda a, b: a_float(a) % a_float(b),
    "MAX": lambda *a: max(a), "MIN": lambda *a: min(a),
    "SQRT": lambda n: math.sqrt(a_float(n)),
    "BETWEEN": lambda v, a, b: _cmp(v, a) >= 0 and _cmp(v, b) <= 0,
    "INLIST": lambda v, *l: any(_cmp(v, x) == 0 for x in l),
    "TRANSFORM": transform,
    "STRTRAN": lambda s, a, b="": _str_valor(s).replace(_str_valor(a), _str_valor(b)),
    "TYPE": lambda s: "C",
}


class Contexto:
    """Resuelve nombres: alias.campo, m.variable o campo suelto, sin importar mayúsculas."""

    def __init__(self, fila=None, variables=None, funciones=None):
        self.fila = fila or {}
        self.variables = variables or {}
        self.funciones = funciones or {}

    def valor(self, nombre):
        n = nombre.lower()
        if n.startswith("m."):
            n = n[2:]
            if n in self.variables:
                return self.variables[n]
            return self.fila.get(n)
        if n in self.fila:
            return self.fila[n]
        if n in self.variables:
            return self.variables[n]
        if "." in n:
            alias, campo = n.split(".", 1)
            if campo in self.fila:
                return self.fila[campo]
            if campo in self.variables:
                return self.variables[campo]
        return None


# ---------------------------------------------------------------- parser (Pratt)

_BIN = {
    ".OR.": (1, lambda a, b: bool(a) or bool(b)),
    ".AND.": (2, lambda a, b: bool(a) and bool(b)),
    "=": (4, lambda a, b: _cmp(a, b) == 0), "==": (4, _igual_exacto),
    "<>": (4, lambda a, b: _cmp(a, b) != 0), "#": (4, lambda a, b: _cmp(a, b) != 0),
    "!=": (4, lambda a, b: _cmp(a, b) != 0),
    "<": (4, lambda a, b: _cmp(a, b) < 0), ">": (4, lambda a, b: _cmp(a, b) > 0),
    "<=": (4, lambda a, b: _cmp(a, b) <= 0), ">=": (4, lambda a, b: _cmp(a, b) >= 0),
    "$": (4, lambda a, b: _str_valor(a) in _str_valor(b)),
    "+": (5, _mas), "-": (5, _menos),
    "*": (6, lambda a, b: _num_res(a_float(a) * a_float(b))),
    "/": (6, lambda a, b: a_float(a) / a_float(b) if a_float(b) else 0.0),
    "%": (6, lambda a, b: a_float(a) % a_float(b)),
    "^": (8, lambda a, b: a_float(a) ** a_float(b)), "**": (8, lambda a, b: a_float(a) ** a_float(b)),
}


class _Parser:
    def __init__(self, texto):
        self.texto = texto
        self.t = tokens(texto)
        self.i = 0

    def ver(self):
        return self.t[self.i]

    def tomar(self):
        tk = self.t[self.i]
        self.i += 1
        return tk

    def esperar(self, v):
        k, x = self.tomar()
        if x != v:
            raise ErrorExpr(f"Se esperaba '{v}' en {self.texto!r}")

    def expr(self, prec=0):
        izq = self.prefijo()
        while True:
            k, v = self.ver()
            op = v.upper() if isinstance(v, str) else v
            if k not in ("op", "log") or op not in _BIN:
                break
            p, f = _BIN[op]
            if p <= prec and not (op in ("^", "**") and p == prec):
                break
            self.tomar()
            der = self.expr(p)
            izq = (lambda f, a, b: lambda c: f(a(c), b(c)))(f, izq, der)
        return izq

    def prefijo(self):
        k, v = self.tomar()
        if k == "num":
            n = float(v) if "." in v else int(v)
            return lambda c: n
        if k == "cad":
            s = v[1:-1]
            return lambda c: s
        if k == "fecha":
            d = _ctod(v[1:-1])
            return lambda c: d
        if k == "log":
            if v in (".T.", ".Y."):
                return lambda c: True
            if v in (".F.", ".N."):
                return lambda c: False
            if v == ".NOT.":
                e = self.expr(3)
                return lambda c: not e(c)
        if k == "op":
            if v == "(":
                e = self.expr()
                self.esperar(")")
                return e
            if v == "-":
                e = self.expr(7)
                return lambda c: -a_float(e(c))
            if v == "+":
                return self.expr(7)
            if v == "!":
                e = self.expr(3)
                return lambda c: not e(c)
        if k == "id":
            if self.ver() == ("op", "("):
                return self.llamada(v)
            nombre = v
            return lambda c: c.valor(nombre)
        raise ErrorExpr(f"Expresión inválida: {self.texto!r}")

    def llamada(self, nombre):
        self.tomar()  # (
        args = []
        if self.ver() != ("op", ")"):
            while True:
                args.append(self.expr())
                if self.ver() == ("op", ","):
                    self.tomar()
                    continue
                break
        self.esperar(")")
        n = nombre.upper()
        if n == "IIF":
            cond, si, no = (args + [lambda c: None] * 3)[:3]
            return lambda c: si(c) if cond(c) else no(c)
        if n in ("EOF", "BOF", "DELETED", "FOUND"):
            return lambda c: False
        if n in ("RECNO", "RECCOUNT"):
            return lambda c: c.valor("_recno") or 0
        # Abreviaturas de 4 letras de FoxPro (ALLT, SUBS, TRAN...)
        f = FUNCIONES.get(n) or next((g for k, g in FUNCIONES.items() if len(n) >= 4 and k.startswith(n)), None)

        def llamar(c, f=f, n=n, args=args):
            fn = c.funciones.get(n) or f
            if fn is None:
                raise ErrorExpr(f"Función no soportada: {n}")
            return fn(*[a(c) for a in args])
        return llamar


_CACHE = {}


def compilar(texto):
    texto = (texto or "").strip()
    if texto not in _CACHE:
        if not texto:
            _CACHE[texto] = lambda c: ""
        else:
            p = _Parser(texto)
            e = p.expr()
            if p.ver()[0] != "fin":
                raise ErrorExpr(f"Sobra texto en {texto!r}")
            _CACHE[texto] = e
    return _CACHE[texto]


def evaluar(texto, fila=None, variables=None):
    return compilar(texto)(Contexto(fila, variables))
