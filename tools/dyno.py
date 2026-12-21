"""Banc de puissance embarque : puissance corrigee depuis une passe EMU.

Chaine de transmission MESUREE sur la voiture (recoupee au manuel a moins de 1 %) :
pont 4.150, circonference de roulement 1.848 m, 2e 1.843 / 3e 1.307 / 5e 0.830.
PerfExpert est configure avec un pont de 3.850 : son axe des regimes est 7.8 % trop bas.
"""
from __future__ import annotations
import json, math

PONT = 4.150
CIRC = 1.848                      # m, roulement reel (geometrique 1.905, ecrasement 3 %)
RAPPORTS = {2: 1.843, 3: 1.307, 5: 0.830}
MASSE_VIDE = 1220.0
G = 9.81
INERTIE = 1.05                    # masses tournantes ramenees a la masse translatee

# Valeurs par defaut, a remplacer par une mesure de deceleration libre (voir coastdown()).
SCX_DEFAUT = 0.641                # catalogue PerfExpert, JAMAIS mesure sur cette voiture
CRR_DEFAUT = 0.013


def kmh_par_tr(rapport: int) -> float:
    return CIRC * 60.0 / 1000.0 / (RAPPORTS[rapport] * PONT)


def pression_vapeur(t_c: float, hr_pct: float) -> float:
    """Pression partielle de vapeur d'eau en hPa (formule de Magnus)."""
    es = 6.1078 * 10.0 ** (7.5 * t_c / (t_c + 237.3))
    return es * max(0.0, min(100.0, hr_pct)) / 100.0


def densite_air(t_c: float, p_hpa: float, hr_pct: float) -> float:
    """Masse volumique de l'air humide, kg/m3. L'air humide est PLUS LEGER que l'air sec."""
    pv = pression_vapeur(t_c, hr_pct)
    pd = p_hpa - pv
    tk = t_c + 273.15
    return (pd * 100.0) / (287.058 * tk) + (pv * 100.0) / (461.495 * tk)


def facteur_sae(t_c: float, p_hpa: float, hr_pct: float) -> float:
    """Correction SAE J1349 : ramene la puissance mesuree a 990 hPa d'air SEC et 25 C."""
    pd = p_hpa - pression_vapeur(t_c, hr_pct)
    return 1.180 * ((990.0 / pd) * math.sqrt((t_c + 273.15) / 298.15)) - 0.18


def facteur_din(t_c: float, p_hpa: float, hr_pct: float) -> float:
    """Correction DIN 70020 : 1013 hPa d'air sec et 20 C (la norme des 148 ch annonces)."""
    pd = p_hpa - pression_vapeur(t_c, hr_pct)
    return (1013.0 / pd) * math.sqrt((t_c + 273.15) / 293.15)


def vent_de_face(vent_kmh: float, vent_dir_deg: float, cap_deg: float) -> float:
    """Composante de face en km/h (positive = vent contraire).
    La direction meteo est celle d'OU VIENT le vent."""
    return vent_kmh * math.cos(math.radians(vent_dir_deg - cap_deg))


def puissance(v_ms: float, a_ms2: float, masse: float, rho: float,
              scx: float = SCX_DEFAUT, crr: float = CRR_DEFAUT,
              v_air_ms: float | None = None, pente_pct: float = 0.0,
              rendement: float = 0.88) -> float:
    """Puissance moteur en chevaux. v_air = vitesse relative a l'air (vent inclus)."""
    va = v_ms if v_air_ms is None else v_air_ms
    f = (masse * INERTIE * a_ms2
         + 0.5 * rho * scx * va * va
         + crr * masse * G
         + masse * G * pente_pct / 100.0)
    return f * v_ms / rendement / 735.5


def coastdown(vitesses_ms: list[float], temps_s: list[float], masse: float, rho: float):
    """Deduit SCx et Crr d'une deceleration libre au point mort.

    m*dv/dt = -(0.5*rho*SCx*v^2 + Crr*m*g)  =>  -dv/dt = Crr*g + (0.5*rho*SCx/m)*v^2
    Regression lineaire de -dv/dt contre v^2 : l'ordonnee a l'origine donne Crr,
    la pente donne SCx. Plus besoin de faire confiance a une valeur de catalogue.
    """
    xs, ys = [], []
    for i in range(2, len(vitesses_ms) - 2):
        dt = temps_s[i + 2] - temps_s[i - 2]
        if dt <= 0:
            continue
        dv = vitesses_ms[i + 2] - vitesses_ms[i - 2]
        v = vitesses_ms[i]
        if v < 8.0:
            continue
        xs.append(v * v)
        ys.append(-dv / dt)
    if len(xs) < 20:
        return None
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return None
    pente = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    ordonnee = my - pente * mx
    scx = pente * 2.0 * masse / rho
    crr = ordonnee / G
    return {"SCx": scx, "Crr": crr, "points": n,
            "note": "mesure sur la voiture, remplace les valeurs de catalogue"}


def meteo_a(window: dict, t_ms: float) -> dict | None:
    """Releve meteo le plus proche dans le temps, parmi ceux enregistres pendant la passe."""
    wx = window.get("weather") or []
    if not wx:
        return None
    best = min(wx, key=lambda r: abs(r.get("t_ms", 0) - t_ms))
    d = dict(best.get("data") or {})
    d["_ecart_s"] = abs(best.get("t_ms", 0) - t_ms) / 1000.0
    return d
