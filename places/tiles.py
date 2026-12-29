#!/usr/bin/env python3
"""Nearrow yer verisi: OSM -> sıkıştırılmış bölge kareleri.

İki adım:
  extract   : osmium'un geojsonseq çıktısını (stdin) okur, Nearrow kategorilerine
              ayırır, kısa bir TSV yazar (ülke başına bir dosya).
  merge     : tüm ülke TSV'lerini birleştirir, tekrarları atar ve
              <out>/places/<iy>/<ix>.json karelerini + coverage.json'u yazar.

Kare: 0.25 derece (~28 km). En geniş arama yarıçapı 8 km olduğu için uygulama
en fazla 4 kare indirir. Koordinatlar 1e-4 derece (~11 m) tamsayı ve sıralı
farklar olarak tutulur; Pages dosyaları ayrıca gzip ile sunar.

Kare biçimi (v1):
  {"v":1,"c":"eeab..","y":[...],"x":[...],"n":["ad",...]}
  c: her yer için tek harflik kategori kodu (KOD tablosu)
  y,x: kare güney-batı köşesine göre 1e-4 derece; y sıralı ve fark kodlu,
       x her satırda bir öncekine göre fark
  n: ad ("" = adsız)
Sadece Python standart kütüphanesi kullanır.
"""
import argparse, glob, json, math, os, re, sys

KARE = 0.25
OLCEK = 10000  # 1e-4 derece

# kod -> açıklama (uygulamadaki CATS ile aynı mantık)
KOD = {
    "e": "eczane",
    "t": "tekel (alcohol/wine/beverages/kiosk + alkol satan marketler)",
    "T": "tekel yedeği (alkol sattığı bilinmeyen market/bakkal)",
    "b": "bar/pub/biergarten/nightclub",
    "h": "hastane / sağlık merkezi / ASM",
    "H": "klinik (hastane yedeği)",
    "p": "polis (zabıta hariç)",
    "w": "umumi tuvalet",
    "m": "cami (tuvalet yedeği)",
    "M": "AVM (tuvalet yedeği)",
    "f": "benzinlik (tuvalet yedeği)",
    "F": "zincir fast-food (tuvalet yedeği)",
    "s": "istasyon (tuvalet yedeği)",
    "a": "ATM/banka",
}
# --- Alkol satan marketler (tekel kategorisine birincil olarak girer) ---
# Market/bakkal varsayılanı "T" (yedek). Aşağıdaki kurallarla alkol sattığı bilinenler "t" olur.
# 1) OSM etiketi: drink:beer/wine/spirits=yes|retail ya da alcohol=yes -> t; alcohol=no -> hiç girmez.
# 2) Marka kuralı ülkeye göre (MARKA_EVET / MARKA_HAYIR).
# 3) Süpermarketlerin genelde alkol sattığı ülkelerde (ALKOLLU_BOLGE) her süpermarket t;
#    bakkal/convenience yalnız etiket ya da marka ile.
ALKOLLU_KITA = {"europe", "north-america", "us", "south-america", "central-america", "australia-oceania"}
ALKOLLU_ULKE = {"russia", "japan", "south-korea", "china", "taiwan", "philippines", "thailand", "vietnam",
                "cambodia", "laos", "mongolia", "israel-and-palestine", "georgia", "armenia", "south-africa",
                "namibia", "botswana"}
# Müslüman çoğunluklu / alkolü kısıtlı ülkeler kıtası "alkollü" olsa bile genel kural dışı
ALKOLSUZ_ULKE = {"turkey", "azerbaijan"}
# Ülke -> alkol sattığı bilinen markalar (küçük harf, ada/markaya "içerir" eşleşmesi)
MARKA_EVET = {
    "turkey": ["migros", "macrocenter", "macro center", "metro", "tekel"],
    "*": ["aldi", "lidl", "carrefour", "auchan", "tesco", "sainsbury", "spar", "rewe", "edeka", "kaufland",
          "netto", "penny", "billa", "albert heijn", "jumbo", "mercadona", "conad", "esselunga", "coop",
          "denner", "intermarché", "leclerc", "monoprix", "franprix", "casino", "biedronka", "żabka",
          "7-eleven", "walmart", "kroger", "target", "costco", "safeway", "whole foods", "trader joe",
          "pyaterochka", "magnit", "perekrestok", "family mart", "familymart", "lawson", "circle k"],
}
# Alkol satmadığı bilinen zincirler: tekel kategorisine hiç girmez (yedek "T" olarak da).
# Aynı kural uygulamada: index.html NOALC / noAlcohol(). katla() edilmiş ada uygulanır.
MARKA_HAYIR = {
    "turkey": re.compile(r"^(sok|bim|file)( ?market\w*)?\b(?!.*\b(tekel|bufe))"
                         r"|\b(sok market|a ?101|carrefour ?(sa)?|hakmar|tarim kredi|halk ekmek)\b"),
    "switzerland": re.compile(r"\b(migros|migrolino)\b"),  # İsviçre Migros alkol satmaz (2022 oylaması)
}


def katla(s):
    """Türkçe harfleri sadeleştirir: "BİM" / "Bim" / "BIM" -> "bim", "ŞOK" -> "sok"."""
    s = re.sub("[İIı]", "i", s or "").lower().translate(str.maketrans("şçğöü", "scgou"))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


ALKOL_ETIKET = ("drink:beer", "drink:wine", "drink:spirits", "drink:alcohol", "alcohol")


def _marka_eslesir(ad, liste):
    norm = lambda x: " " + re.sub(r"[^\w]+", " ", x.lower()).strip() + " "
    ad = norm(ad)
    return any(norm(m) in ad for m in liste if m)


def alkol_satmaz(t, bolge):
    """True = alkol satmadığı biliniyor, tekel kategorisinde hiç gösterilmez."""
    if t.get("alcohol") == "no":
        return True
    if any(t.get(k) in ("yes", "retail", "only") for k in ALKOL_ETIKET):
        return False
    r = MARKA_HAYIR.get(bolge)
    return bool(r) and any(r.search(katla(t.get(k))) for k in ("brand", "name", "operator"))


def alkol_satar(t, bolge, ust):
    """Market/bakkal için: True = alkol sattığı biliniyor (t), False = yedek (T)."""
    for k in ALKOL_ETIKET:
        if t.get(k) in ("yes", "retail", "only"):
            return True
    ad = " ".join(x for x in (t.get("brand", ""), t.get("name", ""), t.get("operator", "")) if x)
    if _marka_eslesir(ad, MARKA_EVET.get(bolge, [])):
        return True
    genel = bolge not in ALKOLSUZ_ULKE and (ust in ALKOLLU_KITA or bolge in ALKOLLU_ULKE)
    if not genel:
        return False
    if _marka_eslesir(ad, MARKA_EVET["*"]):
        return True
    return t.get("shop") == "supermarket"


SAGLIK_AD = re.compile(r"(aile sağlığı|sağlık ocağı|acil|poliklini)", re.I)


def kodlar(t, bolge="", ust=""):
    a, s = t.get("amenity", ""), t.get("shop", "")
    k = []
    if a == "pharmacy":
        k.append("e")
    if alkol_satmaz(t, bolge):
        pass
    elif s in ("alcohol", "wine", "beverages", "kiosk"):
        k.append("t")
    elif s in ("convenience", "supermarket"):
        k.append("t" if alkol_satar(t, bolge, ust) else "T")
    if a in ("bar", "pub", "biergarten", "nightclub"):
        k.append("b")
    if a == "hospital" or t.get("healthcare") == "centre" or \
            (a in ("clinic", "doctors") and SAGLIK_AD.search(t.get("name", ""))):
        k.append("h")
    elif a == "clinic":
        k.append("H")
    if a == "police" and not re.search(r"zabıta", t.get("name", ""), re.I):
        k.append("p")
    if a == "toilets" and t.get("access", "") not in ("private", "customers", "no"):
        k.append("w")
    if a == "place_of_worship" and t.get("religion") == "muslim":
        k.append("m")
    if s in ("mall", "department_store"):
        k.append("M")
    if a == "fuel":
        k.append("f")
    if a == "fast_food" and t.get("brand"):
        k.append("F")
    if t.get("railway") == "station":
        k.append("s")
    if a in ("atm", "bank"):
        k.append("a")
    return k


def merkez(g):
    """Basit merkez: nokta ise kendisi, değilse dış halkanın köşe ortalaması."""
    tip, c = g.get("type"), g.get("coordinates")
    if tip == "Point":
        return c[1], c[0]
    if tip == "LineString":
        pts = c
    elif tip == "Polygon":
        pts = c[0]
    elif tip == "MultiPolygon":
        pts = max((p[0] for p in c), key=len)
    elif tip == "MultiLineString":
        pts = max(c, key=len)
    else:
        return None
    if not pts:
        return None
    return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)


def ayikla(cikis, bolge="", ust=""):
    n = 0
    with open(cikis, "w", encoding="utf-8") as out:
        for satir in sys.stdin:
            satir = satir.strip().lstrip("\x1e")
            if not satir:
                continue
            try:
                f = json.loads(satir)
            except ValueError:
                continue
            p = f.get("properties") or {}
            k = kodlar(p, bolge, ust)
            if not k or not f.get("geometry"):
                continue
            m = merkez(f["geometry"])
            if not m:
                continue
            oid = f"{p.get('@type', '')[:1]}{p.get('@id', '')}"
            ad = (p.get("name") or p.get("brand") or "").replace("\t", " ").replace("\n", " ").strip()[:48]
            for kod in k:
                out.write(f"{oid}\t{kod}\t{m[0]:.5f}\t{m[1]:.5f}\t{ad}\n")
                n += 1
    print(f"{n} kayıt -> {cikis}", file=sys.stderr)


def birlestir(girdiler, cikis):
    kareler, gorulen = {}, set()
    for yol in girdiler:
        with open(yol, encoding="utf-8") as f:
            for satir in f:
                p = satir.rstrip("\n").split("\t")
                if len(p) < 5:
                    continue
                oid, kod, la, lo, ad = p[0], p[1], float(p[2]), float(p[3]), p[4]
                if (oid, kod) in gorulen:  # Geofabrik ülke dosyaları sınırda örtüşür
                    continue
                gorulen.add((oid, kod))
                iy, ix = math.floor(la / KARE), math.floor(lo / KARE)
                y = round((la - iy * KARE) * OLCEK)
                x = round((lo - ix * KARE) * OLCEK)
                kareler.setdefault((iy, ix), []).append((y, x, kod, ad))

    toplam_b = 0
    for (iy, ix), l in kareler.items():
        l.sort()
        c, ys, xs, ns, py, px = [], [], [], [], 0, 0
        for y, x, kod, ad in l:
            c.append(kod)
            ys.append(y - py)
            xs.append(x - px)
            ns.append(ad)
            py, px = y, x
        d = os.path.join(cikis, "places", str(iy))
        os.makedirs(d, exist_ok=True)
        veri = json.dumps({"v": 1, "c": "".join(c), "y": ys, "x": xs, "n": ns},
                          ensure_ascii=False, separators=(",", ":"))
        with open(os.path.join(d, f"{ix}.json"), "w", encoding="utf-8") as f:
            f.write(veri)
        toplam_b += len(veri.encode())

    # kapsam: dolu kareler, satır başına [ix_baslangic, uzunluk] dizileri
    satirlar = {}
    for iy, ix in sorted(kareler):
        r = satirlar.setdefault(iy, [])
        if r and r[-1][0] + r[-1][1] == ix:
            r[-1][1] += 1
        else:
            r.append([ix, 1])
    with open(os.path.join(cikis, "places", "coverage.json"), "w") as f:
        json.dump({"v": 1, "tile": KARE, "scale": OLCEK, "codes": KOD,
                   "rows": {str(k): v for k, v in satirlar.items()}}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(gorulen)} yer, {len(kareler)} kare, {toplam_b / 1e6:.1f} MB (gzip öncesi)")


def main():
    ap = argparse.ArgumentParser()
    alt = ap.add_subparsers(dest="komut", required=True)
    a1 = alt.add_parser("extract")
    a1.add_argument("cikis")
    a1.add_argument("--region", default="", help="Geofabrik bölge id (ör. turkey, us/texas)")
    a1.add_argument("--parent", default="", help="Geofabrik üst bölge (ör. europe, us)")
    a2 = alt.add_parser("merge")
    a2.add_argument("klasor", help="ülke TSV'lerinin olduğu klasör")
    a2.add_argument("cikis", help="Pages sitesinin kök klasörü")
    a = ap.parse_args()
    if a.komut == "extract":
        ayikla(a.cikis, a.region.split("/")[-1] if a.region.startswith("us/") else a.region, a.parent)
    else:
        birlestir(sorted(glob.glob(os.path.join(a.klasor, "**", "*.tsv"), recursive=True)), a.cikis)


if __name__ == "__main__":
    main()
