"""Resumen financiero simple del año (PDF de 3 páginas): totales, ingresos vs. salidas mes a mes,
transferencias a cada socio y detalle de salidas con las que más subieron marcadas en rojo.

Uso:
    python informe_simple.py [2026]          -> salida/Resumen_Virtus_2026.html y .pdf

Lee datos/virtus_mensual.json (lo genera extraer_datos.py). Montos en pesos de cada mes.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

AQUI = Path(__file__).parent
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SOCIOS = ["JPM", "GF", "MG", "MC"]
NOMBRES = {"JPM": "JPM", "GF": "GF", "MG": "MG", "MC": "MC"}

# Detalle de salidas: (rubro para agrupar, subrubro, patrón sobre el concepto). El primero que coincide gana.
SUBRUBROS = [
    ("Equipo comercial", "Comercial fijo (Rocío)", r"comercial \(rocio|^comercial"),
    ("Equipo comercial", "Variable comercial (Rocío)", r"variable"),
    ("Equipo comercial", "Prospección (Martina)", r"martina"),
    ("Equipo comercial", "Aguinaldo (SAC)", r"\bsac\b|aguinaldo"),
    ("Equipo comercial", "Otros de personal", r"lucila|sindicato"),
    ("Servicios", "Call center", r"call center|llamadas"),
    ("Servicios", "Contadora", r"contadora"),
    ("Servicios", "Alquiler y teléfono", r"alquiler|tel[eé]fono"),
    ("Servicios", "Tarjeta de crédito", r"^tarjeta$"),
    ("Servicios", "Fee Equifax", r"fee"),
    ("Impuestos", "IVA", r"\biva\b"),
    ("Impuestos", "Ganancias", r"ganan|ganac"),
    ("Impuestos", "Otros impuestos (VEP, IIBB, varios)", r"vep|iibb|impuesto|sellos"),
    ("Impuestos", "Imp. al cheque y bancos", r"cr[eé]d.*d[eé]b|sicreb|banco"),
    ("Promoción", "Altas amigas (referidos)", r"amigas|altas"),
    ("Promoción", "Eventos y regalos", r"evento|regalos|sponsor|sticker|mates|impresiones"),
    ("Otros", "Reintegros y viajes", r"reintegr|viaje|gastos ro|lucio|mariano gastos"),
    ("Otros", "Honorarios extraordinarios", r"grossi|facundo|honorarios"),
]
# Una salida "sube" si el promedio de los últimos 3 meses supera al de los meses anteriores del año
# en al menos 50% y en al menos 250.000 $ por mes.
SUBA_PCT, SUBA_ABS = 0.5, 250_000

AZUL, NARANJA, ROJO, GRIS = "#2a78d6", "#eb6834", "#d03b3b", "#c3c2b7"
COL_SOCIO = {"JPM": "#2a78d6", "GF": "#eb6834", "MG": "#1baf7a", "MC": "#eda100"}


def M(x: float, dec: int = 1) -> str:
    return f"{x / 1e6:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def P(x: float) -> str:
    return "$ " + f"{x:,.0f}".replace(",", ".")


def etiqueta(mes: str) -> str:
    return f"{MESES[int(mes[5:]) - 1]}-{mes[2:4]}"


def subrubro(concepto: str) -> tuple[str, str]:
    c = concepto.lower().strip()
    for rubro, sub, patron in SUBRUBROS:
        if re.search(patron, c):
            return rubro, sub
    return "Otros", "Otros"


def grafico_mensual(ms: list[dict]) -> str:
    """Barras agrupadas: cobrado vs. salidas por mes, con el valor encima de cada barra."""
    w, h, L, B, T = 720, 300, 44, 46, 22
    pw, ph = w - L - 8, h - T - B
    mx = max(max(m["ingreso"], m["total_gastos"]) for m in ms)
    paso = 10e6 if mx > 30e6 else 5e6
    top = paso * (int(mx / paso) + 1)
    sy = lambda v: T + ph - ph * v / top
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="system-ui,-apple-system,Segoe UI,sans-serif">']
    v = 0
    while v <= top + 1:
        out.append(f'<line x1="{L}" x2="{w - 8}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" stroke="{"#c3c2b7" if v == 0 else "#e1e0d9"}"/>'
                   f'<text x="{L - 6}" y="{sy(v) + 4:.1f}" font-size="10" fill="#6f6d67" text-anchor="end">{M(v, 0)} M</text>')
        v += paso
    gw = pw / len(ms)
    bw = min(24, gw * 0.36)
    for i, m in enumerate(ms):
        cx = L + gw * i + gw / 2
        for j, (val, col) in enumerate(((m["ingreso"], AZUL), (m["total_gastos"], NARANJA))):
            x = cx - bw - 1 + j * (bw + 2)
            y = sy(val)
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{T + ph - y:.1f}" rx="3" fill="{col}"/>')
            out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 3:.1f}" font-size="8.5" fill="#0b0b0b" text-anchor="middle">{M(val)}</text>')
        res = m["ingreso"] - m["total_gastos"]
        out.append(f'<text x="{cx:.1f}" y="{h - B + 15}" font-size="10.5" fill="#0b0b0b" text-anchor="middle" font-weight="600">{etiqueta(m["mes"])}</text>')
        out.append(f'<text x="{cx:.1f}" y="{h - B + 30}" font-size="9.5" fill="{"#006300" if res >= 0 else ROJO}" text-anchor="middle">{"+" if res >= 0 else ""}{M(res)}</text>')
    out.append(f'<text x="0" y="{h - B + 30}" font-size="8.5" fill="#6f6d67">Result.</text>')
    out.append("</svg>")
    return "".join(out)


COL_RUBRO = {"Equipo comercial": "#2a78d6", "Servicios": "#1baf7a", "Impuestos": "#eb6834", "Promoción": "#eda100", "Otros": "#e87ba4"}


def grafico_apilado(ms: list[dict], filas: list[dict]) -> str:
    """Salidas de cada mes apiladas por rubro, con el total encima."""
    w, h, L, B, T = 720, 250, 44, 26, 18
    pw, ph = w - L - 8, h - T - B
    por = {r: [sum(f["por_mes"].get(m["mes"], 0) for f in filas if f["rubro"] == r) for m in ms] for r in COL_RUBRO}
    tot = [sum(por[r][i] for r in COL_RUBRO) for i in range(len(ms))]
    paso = 5e6
    top = paso * (int(max(tot) / paso) + 1)
    sy = lambda v: ph * v / top
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="system-ui,-apple-system,Segoe UI,sans-serif">']
    v = 0
    while v <= top + 1:
        y = T + ph - sy(v)
        out.append(f'<line x1="{L}" x2="{w - 8}" y1="{y:.1f}" y2="{y:.1f}" stroke="{"#c3c2b7" if v == 0 else "#e1e0d9"}"/>'
                   f'<text x="{L - 6}" y="{y + 4:.1f}" font-size="10" fill="#6f6d67" text-anchor="end">{M(v, 0)} M</text>')
        v += paso
    gw = pw / len(ms)
    bw = min(34, gw * 0.6)
    for i, m in enumerate(ms):
        x = L + gw * i + (gw - bw) / 2
        y = T + ph
        for r, col in COL_RUBRO.items():
            hh = sy(por[r][i])
            if hh <= 0:
                continue
            y -= hh
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(0, hh - 1.5):.1f}" fill="{col}"/>')
        out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 4:.1f}" font-size="9" fill="#0b0b0b" text-anchor="middle">{M(tot[i])}</text>')
        out.append(f'<text x="{x + bw / 2:.1f}" y="{h - 8}" font-size="10.5" fill="#0b0b0b" text-anchor="middle" font-weight="600">{etiqueta(m["mes"])}</text>')
    out.append("</svg>")
    return "".join(out)


def barras_h(items: list[tuple[str, float, str]], ancho: int = 720, alto_fila: int = 24, etiqueta_w: int = 230) -> str:
    """Barras horizontales simples con el monto al final."""
    h = len(items) * alto_fila + 6
    mx = max(v for _, v, _ in items) or 1
    out = [f'<svg viewBox="0 0 {ancho} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="system-ui,-apple-system,Segoe UI,sans-serif">']
    for i, (lab, v, col) in enumerate(items):
        y = i * alto_fila + 3
        bw = max(2, (ancho - etiqueta_w - 120) * v / mx)
        out.append(f'<text x="{etiqueta_w - 8}" y="{y + alto_fila / 2 + 4}" font-size="11.5" fill="{ROJO if col == ROJO else "#0b0b0b"}" '
                   f'text-anchor="end"{" font-weight=\"600\"" if col == ROJO else ""}>{html.escape(lab)}</text>')
        out.append(f'<rect x="{etiqueta_w}" y="{y + 4}" width="{bw:.1f}" height="{alto_fila - 9}" rx="3" fill="{col}"/>')
        out.append(f'<text x="{etiqueta_w + bw + 6:.1f}" y="{y + alto_fila / 2 + 4}" font-size="11" fill="#0b0b0b">{M(v)} M</text>')
    out.append("</svg>")
    return "".join(out)


def armar(anio: str) -> str:
    d = json.loads((AQUI / "datos" / "virtus_mensual.json").read_text())
    ms = [m for m in d["meses"] if m["mes"].startswith(anio) and m.get("ingreso")]
    if len(ms) < 4:
        sys.exit(f"Hay pocas liquidaciones de {anio} para el resumen.")
    rango = f"{etiqueta(ms[0]['mes'])} a {etiqueta(ms[-1]['mes'])}"
    ult3, ant = ms[-3:], ms[:-3]

    tot_ing = sum(m["ingreso"] for m in ms)
    tot_gas = sum(m["total_gastos"] for m in ms)
    tot_res = sum(m["resguardo"] for m in ms)
    tot_rep = sum(m["neto_socios"] for m in ms)
    tot_rei = sum(sum(m["reintegros"].values()) for m in ms)

    # --- salidas por subrubro y mes
    sub = defaultdict(lambda: defaultdict(float))
    rubro_de = {}
    for m in ms:
        for g in m["gastos"]:
            r, s = subrubro(g["concepto"])
            sub[s][m["mes"]] += g["monto"]
            rubro_de[s] = r
    filas = []
    for s, por_mes in sub.items():
        total = sum(por_mes.values())
        if total < 1:
            continue
        p_ant = sum(por_mes.get(m["mes"], 0) for m in ant) / len(ant)
        p_ult = sum(por_mes.get(m["mes"], 0) for m in ult3) / len(ult3)
        sube = p_ult - p_ant >= SUBA_ABS and (p_ant == 0 or p_ult / p_ant - 1 >= SUBA_PCT)
        filas.append({"sub": s, "rubro": rubro_de[s], "total": total, "por_mes": por_mes, "p_ant": p_ant, "p_ult": p_ult, "sube": sube})
    orden_rubros = ["Equipo comercial", "Servicios", "Impuestos", "Promoción", "Otros"]
    filas.sort(key=lambda f: (orden_rubros.index(f["rubro"]), -f["total"]))
    suben = sorted([f for f in filas if f["sube"]], key=lambda f: -(f["p_ult"] - f["p_ant"]))

    # --- socios
    trans = {s: [m["reparto"].get(s, 0) + m["reintegros"].get(s, 0) for m in ms] for s in SOCIOS}
    rep = {s: sum(m["reparto"].get(s, 0) for m in ms) for s in SOCIOS}
    rei = {s: sum(m["reintegros"].get(s, 0) for m in ms) for s in SOCIOS}

    css = """
    @page { size: A4; margin: 12mm 12mm 14mm; }
    * { box-sizing: border-box; }
    body { font: 12px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; color: #0b0b0b; margin: 0;
           -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    h1 { font-size: 24px; margin: 0 0 2px; } h2 { font-size: 16px; margin: 18px 0 6px; } h3 { font-size: 13px; margin: 12px 0 4px; }
    .sub { color: #52514e; margin: 0 0 12px; }
    .kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 10px 0 4px; }
    .kpi { border: 1px solid #e1e0d9; border-radius: 8px; padding: 8px 10px; }
    .kpi b { display: block; font-size: 19px; margin-top: 2px; } .kpi span { font-size: 11px; color: #52514e; }
    .kpi .n { font-size: 10.5px; color: #6f6d67; display: block; }
    table { border-collapse: collapse; width: 100%; font-size: 10px; font-variant-numeric: tabular-nums; }
    th, td { padding: 3px 5px; border-bottom: 1px solid #e1e0d9; text-align: right; white-space: nowrap; }
    th:first-child, td:first-child { text-align: left; }
    th { color: #52514e; font-weight: 600; }
    tr.total td { font-weight: 700; border-top: 1.5px solid #0b0b0b; }
    tr.rubro td { background: #f3f2ee; font-weight: 700; }
    .rojo, .rojo td:first-child { color: #d03b3b; font-weight: 700; }
    td.rojo { color: #d03b3b; font-weight: 700; }
    .leyenda { display: flex; gap: 16px; font-size: 11px; color: #52514e; margin: 2px 0 4px; }
    .sw { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
    .nota { font-size: 10.5px; color: #52514e; margin-top: 6px; }
    .caja { background: #fdecec; border-left: 4px solid #d03b3b; padding: 8px 10px; border-radius: 6px; font-size: 11.5px; margin: 8px 0; }
    .salto { break-before: page; }
    .pie { font-size: 9.5px; color: #898781; margin-top: 10px; }
    """
    # Página 1: totales y gráfico
    kpis = [
        ("Cobrado de Equifax", tot_ing, f"promedio {M(tot_ing / len(ms))} M por mes"),
        ("Salidas (gastos e impuestos)", tot_gas, f"promedio {M(tot_gas / len(ms))} M por mes"),
        ("Resultado (cobrado − salidas)", tot_ing - tot_gas, f"promedio {M((tot_ing - tot_gas) / len(ms))} M por mes"),
        ("Repartido a socios", tot_rep, "ganancia transferida a los 4 socios"),
        ("Reintegros a socios", tot_rei, "devolución de gastos que pagaron (ya incluidos en salidas)"),
        ("Fondo de resguardo", tot_res, "lo que quedó guardado en la cuenta"),
    ]
    p1 = [f"<h1>Resumen financiero {anio}</h1>",
          f'<p class="sub">Virtus · Franquicia Equifax Cuyo · liquidaciones de {rango} ({len(ms)} meses) · montos en pesos de cada mes</p>',
          '<div class="kpis">' + "".join(f'<div class="kpi"><span>{t}</span><b>$ {M(v)} M</b><span class="n">{n}</span></div>' for t, v, n in kpis) + "</div>",
          "<h2>Ingresos y salidas, mes a mes</h2>",
          f'<div class="leyenda"><span><i class="sw" style="background:{AZUL}"></i>Cobrado de Equifax</span>'
          f'<span><i class="sw" style="background:{NARANJA}"></i>Salidas (gastos e impuestos)</span><span>Valores en millones de $</span></div>',
          grafico_mensual(ms),
          '<table><tr><th>Mes</th><th>Cobrado</th><th>Salidas</th><th>Resultado</th><th>Resguardo</th><th>Repartido a socios</th></tr>'
          + "".join(f'<tr><td>{etiqueta(m["mes"])}</td><td>{P(m["ingreso"])}</td><td>{P(m["total_gastos"])}</td>'
                    f'<td>{P(m["ingreso"] - m["total_gastos"])}</td><td>{P(m["resguardo"])}</td><td>{P(m["neto_socios"])}</td></tr>' for m in ms)
          + f'<tr class="total"><td>Total {anio}</td><td>{P(tot_ing)}</td><td>{P(tot_gas)}</td><td>{P(tot_ing - tot_gas)}</td><td>{P(tot_res)}</td><td>{P(tot_rep)}</td></tr></table>',
          '<p class="nota">El resultado del mes no coincide exacto con lo repartido porque además se aparta el fondo de resguardo y, algunos meses, '
          'se usa saldo que quedó en la cuenta del mes anterior.</p>']

    # Página 2: socios
    tabla_socios = ('<table><tr><th>Mes</th>' + "".join(f"<th>{NOMBRES[s]}</th>" for s in SOCIOS) + "<th>Total</th></tr>"
                    + "".join(f'<tr><td>{etiqueta(m["mes"])}</td>' + "".join(f"<td>{P(trans[s][i])}</td>" for s in SOCIOS)
                              + f'<td><b>{P(sum(trans[s][i] for s in SOCIOS))}</b></td></tr>' for i, m in enumerate(ms))
                    + '<tr class="total"><td>Total</td>' + "".join(f"<td>{P(sum(trans[s]))}</td>" for s in SOCIOS)
                    + f'<td>{P(sum(sum(v) for v in trans.values()))}</td></tr></table>')
    detalle_socios = ('<table><tr><th>Socio</th><th>Reparto (ganancia)</th><th>Reintegros de gastos</th><th>Total transferido</th></tr>'
                      + "".join(f"<tr><td>{NOMBRES[s]}</td><td>{P(rep[s])}</td><td>{P(rei[s])}</td><td><b>{P(rep[s] + rei[s])}</b></td></tr>" for s in SOCIOS)
                      + f'<tr class="total"><td>Total</td><td>{P(sum(rep.values()))}</td><td>{P(sum(rei.values()))}</td><td>{P(sum(rep.values()) + sum(rei.values()))}</td></tr></table>')
    p2 = ['<div class="salto"></div>', f"<h2>Transferencias a cada socio · {rango}</h2>",
          '<p class="sub">Lo que se le transfirió a cada uno en cada liquidación: su parte del reparto más los reintegros de gastos que adelantó.</p>',
          barras_h([(NOMBRES[s], rep[s] + rei[s], COL_SOCIO[s]) for s in sorted(SOCIOS, key=lambda s: -(rep[s] + rei[s]))], etiqueta_w=60),
          tabla_socios, "<h3>Reparto y reintegros del año</h3>", detalle_socios,
          '<p class="nota">Los reintegros de MG incluyen el call center (1 M por mes), que se le transfiere junto con su parte. '
          'Los montos son los del bloque “Transferencias socios final” de cada hoja. En nov-26 la planilla anota además que a JPM se le transfirieron '
          '6 M y el resto se descontó por un pago a Agustina.</p>']

    # Página 3: salidas
    rubro_tot = defaultdict(float)
    for f in filas:
        rubro_tot[f["rubro"]] += f["total"]
    cab = "<tr><th>Salida</th>" + "".join(f"<th>{etiqueta(m['mes'])[:3]}</th>" for m in ms) + \
          f"<th>Total {anio}</th><th>Prom. {etiqueta(ant[0]['mes'])[:3]}–{etiqueta(ant[-1]['mes'])[:3]}</th><th>Prom. {etiqueta(ult3[0]['mes'])[:3]}–{etiqueta(ult3[-1]['mes'])[:3]}</th></tr>"
    cuerpo, rubro_actual = [], None
    for f in filas:
        if f["rubro"] != rubro_actual:
            rubro_actual = f["rubro"]
            cuerpo.append(f'<tr class="rubro"><td colspan="{len(ms) + 1}">{rubro_actual}</td><td>{M(rubro_tot[rubro_actual])}</td><td></td><td></td></tr>')
        celdas = "".join(
            f'<td class="{"rojo" if f["sube"] and m in ult3 and f["por_mes"].get(m["mes"], 0) > f["p_ant"] else ""}">'
            f'{M(f["por_mes"].get(m["mes"], 0)) if f["por_mes"].get(m["mes"], 0) else "·"}</td>' for m in ms)
        cuerpo.append(f'<tr class="{"rojo" if f["sube"] else ""}"><td>{"▲ " if f["sube"] else ""}{html.escape(f["sub"])}</td>{celdas}'
                      f'<td><b>{M(f["total"])}</b></td><td>{M(f["p_ant"], 2)}</td><td>{M(f["p_ult"], 2)}</td></tr>')
    cuerpo.append(f'<tr class="total"><td>Total salidas</td>' + "".join(f"<td>{M(m['total_gastos'])}</td>" for m in ms)
                  + f"<td>{M(tot_gas)}</td><td>{M(sum(m['total_gastos'] for m in ant) / len(ant), 2)}</td><td>{M(sum(m['total_gastos'] for m in ult3) / 3, 2)}</td></tr>")
    principales = sorted(filas, key=lambda f: -f["total"])[:10]
    textos_suba = "".join(
        f"<li><b>{html.escape(f['sub'])}</b>: de {M(f['p_ant'], 2)} M a {M(f['p_ult'], 2)} M por mes"
        + (f" (+{(f['p_ult'] / f['p_ant'] - 1) * 100:.0f}%)" if f["p_ant"] >= 100_000 else " (antes casi no había)") + ".</li>"
        for f in suben)
    p3 = ['<div class="salto"></div>', f"<h2>Principales salidas {anio}</h2>",
          f'<div class="leyenda"><span><i class="sw" style="background:{ROJO}"></i>Subieron más en {etiqueta(ult3[0]["mes"])} a {etiqueta(ult3[-1]["mes"])}</span>'
          f'<span><i class="sw" style="background:{GRIS}"></i>Resto</span><span>Total del año, en millones de $</span></div>',
          barras_h([(f["sub"], f["total"], ROJO if f["sube"] else GRIS) for f in principales], alto_fila=20),
          f"<h3>Salidas de cada mes, por rubro</h3>",
          '<div class="leyenda">' + "".join(f'<span><i class="sw" style="background:{c}"></i>{r}</span>' for r, c in COL_RUBRO.items()) + "<span>millones de $</span></div>",
          grafico_apilado(ms, filas),
          f'<div class="caja"><b>Las que más subieron</b> (promedio de {etiqueta(ult3[0]["mes"])}–{etiqueta(ult3[-1]["mes"])} contra {etiqueta(ant[0]["mes"])}–{etiqueta(ant[-1]["mes"])}):'
          f'<ul style="margin:4px 0 0;padding-left:18px">{textos_suba}</ul></div>',
          '<div class="salto"></div>', f"<h2>Detalle de salidas por mes {anio} (millones de $)</h2>",
          f"<table>{cab}{''.join(cuerpo)}</table>",
          '<p class="nota">En rojo: salidas cuyo promedio de los últimos 3 meses supera al de los meses anteriores en al menos 50% y en al menos '
          '250.000 $ por mes; las celdas rojas son los meses que quedaron por encima del promedio anterior. '
          'Parte de la suba de IVA y Ganancias es un cambio de forma de pago: hasta jul-26 se pagaban como VEP (“Otros impuestos”). '
          'Los 3 M de regalos y evento de nov-26 figuran como recuperables por reintegro.</p>',
          f'<p class="pie">Generado el {dt.date.today():%d/%m/%Y} a partir de la planilla “Calculo transferencias Virtus”. Documento interno.</p>']
    return f'<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Resumen financiero {anio}</title><style>{css}</style></head><body>' \
           + "".join(p1 + p2 + p3) + "</body></html>"


def main(anio: str) -> None:
    salida = AQUI / "salida"
    salida.mkdir(exist_ok=True)
    pag = salida / f"Resumen_Virtus_{anio}.html"
    pag.write_text(armar(anio))
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(**({"executable_path": os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}))
        pg = b.new_page()
        pg.goto(pag.resolve().as_uri())
        pg.pdf(path=str(salida / f"Resumen_Virtus_{anio}.pdf"), format="A4", print_background=True, prefer_css_page_size=True,
               display_header_footer=True, header_template="<span></span>",
               footer_template='<div style="font-size:8px;color:#898781;width:100%;padding:0 12mm;text-align:right">'
                               'Virtus · Resumen financiero · Página <span class="pageNumber"></span> de <span class="totalPages"></span></div>')
        b.close()
    print(f"PDF -> {salida / f'Resumen_Virtus_{anio}.pdf'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(dt.date.today().year))
