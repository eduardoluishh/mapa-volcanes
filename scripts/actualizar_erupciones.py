#!/usr/bin/env python3
"""
Descarga las erupciones en curso del Global Volcanism Program (Smithsonian Institution)
y escribe data/erupciones.json para el mapa «Volcanes del mundo».

Fuente: servicio WFS del GVP (capas E3WebApp_Eruptions1960 y Smithsonian_VOTW_Holocene_Volcanoes),
los mismos datos que alimentan https://volcano.si.edu/gvp_currenteruptions.cfm

Complementa con el reporte semanal Smithsonian/USGS (RSS), que se publica cada semana y trae
la actividad más reciente: https://volcano.si.edu/news/WeeklyVolcanoRSS.xml

Solo usa la biblioteca estándar de Python. Uso:  python3 scripts/actualizar_erupciones.py
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

WFS = "https://webservices.volcano.si.edu/geoserver/GVP-VOTW/ows"
RSS = "https://volcano.si.edu/news/WeeklyVolcanoRSS.xml"
MESES_EN = ["January","February","March","April","May","June","July","August","September","October","November","December"]
MESES_ES = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]
OUT = os.path.join(os.path.dirname(__file__), "..", "data", "erupciones.json")

PAISES = {
    "Indonesia": "Indonesia", "Japan": "Japón", "United States": "Estados Unidos", "Russia": "Rusia",
    "Italy": "Italia", "Iceland": "Islandia", "Ecuador": "Ecuador", "Colombia": "Colombia", "Mexico": "México",
    "Guatemala": "Guatemala", "Nicaragua": "Nicaragua", "Costa Rica": "Costa Rica", "El Salvador": "El Salvador",
    "Chile": "Chile", "Argentina": "Argentina", "Peru": "Perú", "Bolivia": "Bolivia",
    "Papua New Guinea": "Papúa Nueva Guinea", "Vanuatu": "Vanuatu", "Philippines": "Filipinas", "Tonga": "Tonga",
    "New Zealand": "Nueva Zelanda", "DR Congo": "R. D. del Congo", "Ethiopia": "Etiopía", "Tanzania": "Tanzania",
    "France": "Francia", "Antarctica": "Antártida", "Australia": "Australia", "Solomon Islands": "Islas Salomón",
    "India": "India", "Spain": "España", "Portugal": "Portugal", "Greece": "Grecia", "Turkey": "Turquía",
    "Eritrea": "Eritrea", "Cameroon": "Camerún", "Comoros": "Comoras", "United Kingdom": "Reino Unido",
    "Canada": "Canadá", "China": "China", "North Korea": "Corea del Norte", "South Korea": "Corea del Sur",
    "Saudi Arabia": "Arabia Saudita", "Yemen": "Yemen", "Kenya": "Kenia", "Uganda": "Uganda", "Rwanda": "Ruanda",
    "Cape Verde": "Cabo Verde", "Norway": "Noruega", "Montserrat": "Montserrat", "Saint Vincent and the Grenadines": "San Vicente",
    "Grenada": "Granada", "Panama": "Panamá", "Honduras": "Honduras", "Iran": "Irán", "Armenia": "Armenia", "Georgia": "Georgia",
    "Taiwan": "Taiwán", "Fiji": "Fiyi", "Samoa": "Samoa", "Undersea Features": "Fondo marino",
}
TIPOS = {
    "Stratovolcano": "Estratovolcán", "Stratovolcano(es)": "Estratovolcán", "Shield": "Volcán en escudo",
    "Shield(s)": "Volcán en escudo", "Shield(pyroclastic)": "Escudo piroclástico", "Caldera": "Caldera",
    "Caldera(s)": "Caldera", "Complex": "Complejo volcánico", "Compound": "Volcán compuesto",
    "Volcanic field": "Campo volcánico", "Lava dome(s)": "Domo de lava", "Lava dome": "Domo de lava",
    "Pyroclastic cone(s)": "Cono de escoria", "Pyroclastic cone": "Cono de escoria", "Fissure vent(s)": "Fisura",
    "Fissure vent": "Fisura", "Crater rows": "Fila de cráteres", "Lava cone": "Cono de lava", "Lava cone(s)": "Cono de lava",
    "Submarine": "Volcán submarino", "Explosion crater(s)": "Cráter de explosión", "Maar(s)": "Maar", "Cone": "Cono",
    "Tuff cone(s)": "Cono de toba", "Tuff ring(s)": "Anillo de toba",
}

def wfs(layer, cql=None, props=None):
    q = {"service": "WFS", "version": "1.0.0", "request": "GetFeature",
         "typeName": layer, "outputFormat": "application/json"}
    if cql: q["CQL_FILTER"] = cql
    if props: q["propertyName"] = ",".join(props)
    url = WFS + "?" + urllib.parse.urlencode(q)
    last = None
    for intento in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "mapa-volcanes (eduardoluis.blog)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return [f["properties"] for f in json.load(r)["features"]]
        except Exception as e:      # reintenta ante fallas pasajeras del servidor
            last = e; time.sleep(5 * (intento + 1))
    raise SystemExit(f"No se pudo consultar el GVP ({layer}): {last}")

def reporte_semanal():
    """Lee el RSS del reporte semanal. Devuelve (periodo, {gvp: {'fin','inicio','nueva','lat','lon','nombre'}}).
    Si falla, devuelve (None, {}) y el mapa se queda con los datos del WFS."""
    try:
        req = urllib.request.Request(RSS, headers={"User-Agent": "mapa-volcanes (eduardoluis.blog)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            xml = r.read().decode("latin-1")
    except Exception as e:
        print(f"Aviso: no se pudo leer el reporte semanal ({e})")
        return None, {}
    fechas = r"(\d{1,2})(?: (%s))?(?: (\d{4}))?" % "|".join(MESES_EN)
    out, periodo = {}, None
    for it in re.findall(r"<item>(.*?)</item>", xml, re.S):
        t = re.search(r"<title>(.*?)</title>", it, re.S)
        g = re.search(r"#vn_(\d+)", it)
        if not t or not g: continue
        titulo = t.group(1)
        m = re.match(r"(.+?) \((.+?)\) - Report for (.+?) - (.+)$", titulo.strip())
        if not m or "Eruptive" not in m.group(4): continue      # solo actividad eruptiva, no «unrest»
        rango = m.group(3)
        partes = re.findall(r"(\d{1,2})(?: (%s))?(?: (\d{4}))?" % "|".join(MESES_EN), rango)
        if len(partes) < 2: continue
        (d1, m1, y1), (d2, m2, y2) = partes[0], partes[-1]
        m1 = m1 or m2; y2 = int(y2); y1 = int(y1) if y1 else (y2 - 1 if MESES_EN.index(m1) > MESES_EN.index(m2) else y2)
        ini = f"{y1}-{MESES_EN.index(m1)+1:02d}-{int(d1):02d}"; fin = f"{y2}-{MESES_EN.index(m2)+1:02d}-{int(d2):02d}"
        periodo = periodo or {"inicio": ini, "fin": fin}
        pt = re.search(r"<georss:point>\s*([-\d.]+)\s+([-\d.]+)", it)
        out[int(g.group(1))] = {"fin": fin, "inicio_reporte": ini, "nueva": m.group(4).startswith("New"),
                               "nombre": m.group(1), "lat": float(pt.group(1)) if pt else None, "lon": float(pt.group(2)) if pt else None}
    return periodo, out

def fecha(s):
    """'20261115' -> '2026-11-15'; '20260900' -> '2026-09'; vacío -> None"""
    s = (s or "").strip()
    if len(s) != 8 or not s.isdigit(): return None
    y, m, d = s[:4], s[4:6], s[6:]
    if m == "00": return y
    if d == "00": return f"{y}-{m}"
    return f"{y}-{m}-{d}"

def nombre(n):
    """'Lengai, Ol Doinyo' -> 'Ol Doinyo Lengai'"""
    if ", " in n:
        a, b = n.split(", ", 1)
        return f"{b} {a}"
    return n

def pais(p):
    return " / ".join(PAISES.get(x.strip(), x.strip()) for x in (p or "").split("-")) or "—"

def pais_en(p):
    return " / ".join(x.strip() for x in (p or "").split("-") if x.strip()) or "—"

def tipo_en(t):
    t = (t or "").replace("(es)", "").replace("(s)", "").replace("(pyroclastic)", " (pyroclastic)").strip()
    return {"Shield": "Shield volcano", "Complex": "Volcanic complex", "Compound": "Compound volcano",
            "Submarine": "Submarine volcano", "Fissure vent": "Fissure vent"}.get(t, t[:1].upper() + t[1:] if t else "—")

def main():
    erup = wfs("GVP-VOTW:E3WebApp_Eruptions1960", "ContinuingEruption='True'")
    if len(erup) < 5:
        raise SystemExit(f"Respuesta sospechosa del GVP: solo {len(erup)} erupciones en curso")
    periodo, semana = reporte_semanal()
    print(f"Reporte semanal: {len(semana)} volcanes con actividad eruptiva ({periodo})")
    nums = sorted({e["VolcanoNumber"] for e in erup} | set(semana))
    info = {}
    for i in range(0, len(nums), 60):
        lote = nums[i:i + 60]
        for v in wfs("GVP-VOTW:Smithsonian_VOTW_Holocene_Volcanoes",
                     f"Volcano_Number IN ({','.join(map(str, lote))})",
                     ["Volcano_Number", "Volcano_Name", "Country", "Primary_Volcano_Type", "Elevation", "Latitude", "Longitude"]):
            info[v["Volcano_Number"]] = v
    salida = []
    for e in erup:
        v = info.get(e["VolcanoNumber"], {})
        salida.append({
            "gvp": e["VolcanoNumber"],
            "nombre": nombre(v.get("Volcano_Name") or e["VolcanoName"]),
            "pais": pais(v.get("Country")),
            "tipo": TIPOS.get(v.get("Primary_Volcano_Type"), v.get("Primary_Volcano_Type") or "—"),
            "pais_en": pais_en(v.get("Country")),
            "tipo_en": tipo_en(v.get("Primary_Volcano_Type")),
            "altitud": v.get("Elevation"),
            "lat": v.get("Latitude", e.get("LatitudeDecimal")),
            "lon": v.get("Longitude", e.get("LongitudeDecimal")),
            "inicio": fecha(e.get("StartDate")),
            "ultima_actividad": fecha(e.get("EndDate")),
            "iev": e.get("ExplosivityIndexMax"),
        })
    # actualiza con el reporte semanal: última actividad más reciente y erupciones nuevas
    vistos = {x["gvp"]: x for x in salida}
    for vn, r in semana.items():
        if vn in vistos:
            x = vistos[vn]
            if (x["ultima_actividad"] or "") < r["fin"]: x["ultima_actividad"] = r["fin"]
        elif r["nueva"]:
            v = info.get(vn, {})
            x = {"gvp": vn, "nombre": nombre(v.get("Volcano_Name") or r["nombre"]), "pais": pais(v.get("Country")),
                 "tipo": TIPOS.get(v.get("Primary_Volcano_Type"), v.get("Primary_Volcano_Type") or "—"),
                 "pais_en": pais_en(v.get("Country")), "tipo_en": tipo_en(v.get("Primary_Volcano_Type")),
                 "altitud": v.get("Elevation"), "lat": v.get("Latitude", r["lat"]), "lon": v.get("Longitude", r["lon"]),
                 "inicio": None, "ultima_actividad": r["fin"], "iev": None, "nueva": True}
            if x["lat"] is not None and x["lon"] is not None:
                salida.append(x); vistos[vn] = x
    salida.sort(key=lambda x: (x["ultima_actividad"] or "", x["inicio"] or ""), reverse=True)
    datos = {
        "fuente": "Global Volcanism Program, Smithsonian Institution",
        "fuente_url": "https://volcano.si.edu/gvp_currenteruptions.cfm",
        "consultado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reporte_semanal": periodo,
        "reporte_url": "https://volcano.si.edu/reports_weekly.cfm",
        "total": len(salida),
        "erupciones": salida,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    print(f"Listo: {len(salida)} erupciones en curso -> {os.path.normpath(OUT)}")
    for e in salida[:8]:
        print(f"  {e['ultima_actividad']}  desde {e['inicio']}  {e['nombre']} ({e['pais']})")

if __name__ == "__main__":
    main()
