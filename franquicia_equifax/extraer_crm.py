"""Extrae la planilla de gestión de prospectos (una fila por prospecto, p. ej. "PROSPECCIÓN MARTI MDZ").

La planilla tiene columnas de estado (producto, probabilidad, "Contactada por…"), pero casi toda la
información real está en el texto libre de "Comentarios". Por eso cada prospecto se clasifica leyendo
ese texto con reglas simples y explicables (ver ETAPAS). Teléfonos y mails NO se copian: se borran del
texto antes de guardarlo.

Uso:
    python extraer_crm.py RUTA.xlsx [salida.json] [--anio 2026]
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

import openpyxl

# Etapa final de cada prospecto. Se evalúan en orden: la primera que coincide gana.
ETAPAS = [
    ("Ya era cliente", r"ya es cl[ie]+nte|^es client[ea]|ya utiliza equifax|antes ten[ií]a nuestro servicio|comunicad[ao] con mariano"),
    ("Alta lograda", r"gener[oó] el contrato|contrato y es client"),
    ("Número inválido", r"no (corresponde|pertenece) a un abonado|caracter[ií]stica solicitada|me dio equivocado|no est[aá] disponible\" y luego"),
    ("Cierre pendiente", r"esperando que (nos )?envi[eé] (los datos|lo de)|realizar el contrato|generar el contrato"),
    ("Demo o reunión", r"(?<!no quiere )\bdemos?\b|videollamada|\bmeet\b|la reuni[oó]n se realiz|realizar el contrato|lo de atm|personalmente a la oficina|presencialmente"),
    ("Contacto clave sin llamar", r"interesante para prospectar|especial inter[eé]s para prospectar"),
    ("No interesado", r"no est[aá] interesad|no esta interesad|no le interesa|no quiere (incurrir|un gasto|gastar)|jubil|retirad|fallec|me cort[oó]|no est[aá] trabajando|no administra|no hace alquileres|no se justifica|lo dio de baja|dej[oó] de trabajar|se dedica (m[aá]s que nada )?a la (venta|construcci)"),
    ("Interesado en seguimiento", r"interesad|pack de|info por (wpp|app|awpp|mail)|(envi|mand)[eé] info|hacer seguimiento|ro le mand|mje de ro|\\d+ reportes|mora control|propuesta"),
    ("Pidió que lo llamen", r"me pidi[oó] que (lo|la) (vuelva a )?(llam|contact)|vuelva a llamar|ya me devolv|va a enviarme|dsp de las|llamar a partir|llamarlo"),
    ("No contesta", r"no contest|no (me )?atendi|no respondi|no atiende|ocupado|buz[oó]n|apagado|no me contest"),
]
COMPETIDORES = {
    "Codeme": r"codeme",
    "Nosis": r"nos+is",
    "Riesgo Online": r"rie[sg]+o online",
    "Banco Central": r"banco central",
    "Info Experto": r"info exp",
    "Treni": r"treni",
    "Bolsa de Comercio": r"bolsa de comercio",
}
OBJECIONES = {
    "Costo fijo / prefiere prepago": r"costo fijo|gasto fijo|gasto mensual|prepago|tiene un costo|mejor precio",
    "Ya no trabaja o se retira": r"jubil|retirad|no est[aá] trabajando|dej[oó] de trabajar|no administra|no est[aá] ejerciendo",
    "Lo decide otra persona": r"socia|socio|hija|hijo|esposa|hermana|secretaria|sobrin",
    "Desconfianza del canal": r"desconfiad|no va a dar ning|no me cre[ií]a",
}
PRODUCTOS = {
    "Pack de reportes": r"pack|reportes",
    "Mora Control": r"mora control",
    "Porfolio Monitor": r"porfolio",
}
FRANJAS = {"Mañana": r"mañana en la mañana|en la mañana|antes de las 13|media mañana|11(:30)? hs|10:30|de la mañana",
           "Siesta / mediodía": r"siesta|13:30|medio d[ií]a",
           "Tarde": r"en la tarde|16:30|16 hs|18 hs|19 hs|dsp de las 19|antes de las 18"}
SEGUIMIENTO = r"volv[ií] a (llamar|contactar|intentar|escribir)|volver a (contactar|llamar|intentar|probar)|llamar (lunes|martes|mi[eé]rcoles|jueves|viernes)|hacer seguimiento|seguir insistiendo"
WHATSAPP = r"wpp|whats|awpp|\bapp\b"


def norm(s: str) -> str:
    return unicodedata.normalize("NFC", str(s or "")).strip()


def limpiar(txt: str) -> str:
    """Borra mails y números de teléfono del comentario."""
    txt = re.sub(r"\S+@\S+", "[mail]", txt)
    return re.sub(r"\+?\d[\d\s-]{5,}\d", "[tel]", txt)


def clasificar(texto: str) -> str:
    t = texto.lower()
    for etapa, patron in ETAPAS:
        if re.search(patron, t):
            return etapa
    return "Otro"


def etiquetas(texto: str, tabla: dict) -> list[str]:
    t = texto.lower()
    return [k for k, p in tabla.items() if re.search(p, t)]


def fecha(v, anio: int):
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    m = re.fullmatch(r"\s*(\d{1,2})\s*[-/]\s*(\d{1,2})\s*", str(v or ""))
    return dt.date(anio, int(m.group(2)), int(m.group(1))).isoformat() if m else None


# Columna "ESTADO" (si la completan, manda sobre lo que dicen los comentarios).
ESTADO_PLANILLA = {"cerrado": "Alta lograda", "interesado para cierre": "Cierre pendiente", "interesado": "Interesado en seguimiento",
                   "no interesado": "No interesado", "demo": "Demo o reunión", "reunión": "Demo o reunión"}
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
RESUMEN_DIA = re.compile(r"(\d+)\D{0,20}?llamadas?|llamadas?:?\s*(\d+)", re.I)


def leer_agenda(ws, anio: int) -> dict:
    """Hoja "Agenda Semanal": un bloque por semana ("Semana del 5 Octubre"), filas por hora y columnas lunes a viernes.

    Devuelve los totales diarios que se anotan como "28 llamadas, 20 atendieron, 5 interesados" y, por semana, en qué
    horas se agendaron llamadas y qué otras actividades hubo. Las semanas de otro año (plantilla vacía) se ignoran,
    y una semana idéntica a la anterior se marca como copia.
    """
    dias, semanas, actual = [], [], None
    for row in ws.iter_rows():
        for c in row:
            t = norm(c.value)
            m = re.match(r"semana del (\d{1,2})\s*(?:de\s*)?([a-záéíóú]+)\s*(\d{4})?", t.lower())
            if m and MESES.get(m.group(2)):
                a = int(m.group(3) or anio)
                actual = {"inicio": dt.date(a, MESES[m.group(2)], int(m.group(1))).isoformat() if a == anio else None,
                          "titulo": t, "horas_llamadas": [], "actividades": [], "notas": [], "fila": c.row}
                semanas.append(actual)
    for i, sem in enumerate(semanas):
        if not sem["inicio"]:
            continue
        fin = semanas[i + 1]["fila"] if i + 1 < len(semanas) else ws.max_row + 1
        lunes = dt.date.fromisoformat(sem["inicio"])
        for r in range(sem["fila"] + 2, fin):
            hora = ws.cell(r, 2).value
            for d in range(5):
                t = norm(ws.cell(r, 3 + d).value)
                if not t:
                    continue
                nums = re.findall(r"\d+", t)
                if re.search(r"llamadas?", t, re.I) and re.search(r"cont[eé]|atendi", t, re.I) and len(nums) >= 3:
                    ll, at, it = map(float, nums[:3])
                    dias.append({"comercial": "Martina", "fecha": (lunes + dt.timedelta(days=d)).isoformat(), "hoja": "Agenda semanal",
                                 "llamadas": ll, "respondieron": at, "interesados": it, "no_interesados": at - it})
                elif re.fullmatch(r"(llamadas?|lamadas?)\s*", t, re.I) and isinstance(hora, (int, float)):
                    sem["horas_llamadas"].append(int(hora))
                else:
                    sem["actividades"].append(limpiar(t))
            nota = norm(ws.cell(r, 8).value)
            if nota:
                sem["notas"].append(limpiar(nota))
        sem["actividades"] = list(dict.fromkeys(sem["actividades"]))
    validas = [s for s in semanas if s["inicio"] and (s["horas_llamadas"] or s["actividades"] or s["notas"])]
    for prev, s in zip(validas, validas[1:]):
        s["copia_de_la_anterior"] = s["actividades"] == prev["actividades"] and bool(s["actividades"])
    for s in validas:
        s.pop("fila", None)
    return {"dias": dias, "semanas": validas}


def main(xlsx: str, salida: str, anio: int) -> None:
    ws = openpyxl.load_workbook(xlsx, data_only=True).worksheets[0]
    cab = [norm(c).lower() for c in next(ws.iter_rows(max_row=1, values_only=True))]
    col = lambda *claves: next((i for i, c in enumerate(cab) if any(k in c for k in claves)), None)
    c_id, c_nom, c_fecha, c_com = col("id"), col("nombre"), col("fecha"), col("comentario")
    c_prod, c_prob = col("producto"), col("probabilidad")
    c_ro = col("rocio")
    c_estado = col("estado")

    prospectos, ultima_fecha = [], None
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not any(r):
            continue
        com = norm(r[c_com]) if c_com is not None else ""
        if com in ("", "-"):
            com = ""
        f = fecha(r[c_fecha], anio) if c_fecha is not None else None
        if f:
            ultima_fecha = f
        base_heredada = bool(re.search(r"ex contacto de rami|recontactado por ro", com.lower()))
        prospectos.append({
            "id": int(r[c_id]) if isinstance(r[c_id], (int, float)) else None,
            "nombre": norm(r[c_nom]).title() if c_nom is not None else "",
            "fecha": f,
            "fecha_aprox": f or (ultima_fecha if com else None),
            "gestionado": bool(com),
            "etapa": (ESTADO_PLANILLA.get(norm(r[c_estado]).lower()) if c_estado is not None and r[c_estado] else None)
                     or (clasificar(com) if com else "Sin gestionar"),
            "producto_planilla": norm(r[c_prod]) if c_prod is not None else "",
            "probabilidad": norm(r[c_prob]) if c_prob is not None else "",
            "competidores": etiquetas(com, COMPETIDORES),
            "objeciones": etiquetas(com, OBJECIONES),
            "productos": etiquetas(com, PRODUCTOS),
            "franjas": etiquetas(com, FRANJAS),
            "seguimientos": len(re.findall(SEGUIMIENTO, com.lower())),
            "whatsapp": bool(re.search(WHATSAPP, com.lower())),
            "rocio": base_heredada or (c_ro is not None and "sin contactar" not in norm(r[c_ro]).lower()),
            "base_heredada": base_heredada,
            "comentario": limpiar(com),
        })
    Path(salida).parent.mkdir(parents=True, exist_ok=True)
    wb = ws.parent
    hoja_agenda = next((h for h in wb.sheetnames if "agenda" in h.lower()), None)
    agenda = leer_agenda(wb[hoja_agenda], anio) if hoja_agenda else {"dias": [], "semanas": []}
    Path(salida).write_text(json.dumps({"fuente": Path(xlsx).name, "anio": anio, "prospectos": prospectos, "agenda": agenda,
                                       "con_estado": sum(1 for r in ws.iter_rows(min_row=2, values_only=True)
                                                         if c_estado is not None and r[c_estado])},
                                       ensure_ascii=False, indent=1))
    from collections import Counter
    print(f"{len(prospectos)} prospectos -> {salida}")
    print("  " + ", ".join(f"{k}: {v}" for k, v in Counter(p["etapa"] for p in prospectos).most_common()))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    anio = int(sys.argv[sys.argv.index("--anio") + 1]) if "--anio" in sys.argv else 2026
    args = [a for a in args if a != str(anio)]
    if not args:
        sys.exit(__doc__)
    main(args[0], args[1] if len(args) > 1 else str(Path(__file__).parent / "datos" / "crm.json"), anio)
