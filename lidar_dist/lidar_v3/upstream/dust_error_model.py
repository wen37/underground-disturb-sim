from pathlib import Path
import csv

BASE = Path(__file__).resolve().parent

def rows(name):
    with (BASE / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def norm(name):
    return name.replace("–", "-").replace("—", "-")

PSD = {norm(r["label"]): float(r["mass_fraction_full"]) for r in rows("rosin_rammler_mass_fractions.csv")}
MODELS = {norm(r["label"]): r for r in rows("selected_binwise_models.csv")}
CAL = {}
for r in rows("bin_concentration_calibration.csv"):
    CAL.setdefault(norm(r["size_um"]), []).append((float(r["concentration_mg_m3"]), float(r["mass_g"])))
for points in CAL.values(): points.sort()

def input_mass_g(bin_name, concentration_mg_m3):
    p = CAL.get(norm(bin_name), [])
    c = concentration_mg_m3
    if not p or c <= 0: return 0.0
    if c <= p[0][0]: return c*p[0][1]/p[0][0]
    if c > p[-1][0]: raise ValueError(f"{bin_name}: concentration above calibration range")
    for (c0,m0),(c1,m1) in zip(p,p[1:]):
        if c <= c1: return m0+(c-c0)*(m1-m0)/(c1-c0)
    return p[-1][1]

def distance_bias_m(concentration_mg_m3, true_distance_m):
    correction_mm = 0.0
    for name, fraction in PSD.items():
        mass = input_mass_g(name, concentration_mg_m3*fraction)
        p = MODELS.get(norm(name))
        if not p: continue
        if p["amplitude"]:
            d = float(p["amplitude"])*mass**float(p["exponent"])
        else:
            d = float(p["slope"])*max(0.0,mass-float(p["threshold_g"]))
        correction_mm += d
    return -(correction_mm/1000.0)*(true_distance_m/8.149)

def measured_distance_m(concentration_mg_m3, true_distance_m):
    return true_distance_m+distance_bias_m(concentration_mg_m3,true_distance_m)
