"""Redazione del mattino: notizie -> temi -> articoli -> Contraddittorio -> bozze da approvare."""
import os
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
import agenti  # noqa: E402
import config  # noqa: E402
from fonti import raccogli  # noqa: E402

RADICE = Path(__file__).resolve().parent.parent
BOZZE = RADICE / "bozze" / "bozze.json"
OGGI = datetime.now(ZoneInfo("Europe/Rome"))



def acquisto_pulito(x) -> dict | None:
    """Tiene solo {"tipo": "gioco"|"prodotto", "nome": "..."}; tutto il resto diventa None."""
    if not isinstance(x, dict):
        return None
    tipo, nome = str(x.get("tipo", "")).strip(), str(x.get("nome", "")).strip()[:80]
    return {"tipo": tipo, "nome": nome} if tipo in ("gioco", "prodotto") and nome else None

def slug(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:70] + "-" + OGGI.strftime("%Y%m%d")


def leggi(p: Path) -> list:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def main() -> None:
    notizie = raccogli()
    if len(notizie) < 5:
        print("Troppe poche notizie, mi fermo.")
        return
    per_id = {n["id"]: n for n in notizie}

    # Palinsesto del giorno: solo tecnologia, AI, gaming e motori (niente attualità né politica)
    forzate = [a.strip() for a in os.environ.get("AREE", "").split(",") if a.strip()]
    aree_oggi = [a for a in (forzate or config.PALINSESTO[OGGI.weekday()]) if a in config.AREE_AMMESSE]
    print(f"[palinsesto] oggi: {aree_oggi}")
    temi, usati = [], set()
    pubblicati = leggi(RADICE / "content" / "articoli.json")
    gia_pubblicati = [a.get("titolo", "") for a in pubblicati][:10]  # articoli.json ha i più recenti in cima
    scelti = [t for t in gia_pubblicati if t]
    # Le notizie già usate come fonte di un articolo pubblicato non si riscrivono:
    # il 28/12/2026 lo Scout ha riproposto Daihatsu e-Smart Hybrid, uscito il 27/12
    # (prima si passavano allo Scout i 10 titoli più vecchi invece dei più recenti).
    url_usati = {f.get("url") for a in pubblicati[:40] for f in a.get("fonti", []) if isinstance(f, dict)}
    prima = len(notizie)
    notizie = [n for n in notizie if n.get("url") not in url_usati]
    if prima != len(notizie):
        print(f"[palinsesto] tolte {prima - len(notizie)} notizie già usate in articoli pubblicati")
    per_id = {n["id"]: n for n in notizie}

    def prova(area: str) -> bool:
        if area == "libero":
            pool, sezioni = [n for n in notizie if n["area"] in config.SEZIONI], config.SEZIONI
        elif area == "ai":
            # i feed AI coincidono con quelli tecnologia (le notizie duplicate vengono scartate): uso entrambe
            pool, sezioni = [n for n in notizie if n["area"] in ("ai", "tecnologia")], ["ai"]
        else:
            pool, sezioni = [n for n in notizie if n["area"] == area], [area]
        pool = [n for n in pool if n["id"] not in usati]  # una storia non va scritta due volte
        tema = agenti.scout(pool, area, sezioni, scelti)
        if not tema:
            print(f"[scout] nessun tema valido per '{area}'")
            return False
        if tema.get("sezione") not in sezioni:
            tema["sezione"] = sezioni[0]
        tema["_area"] = area
        usati.update(tema.get("ids", []))
        temi.append(tema)
        scelti.append(tema.get("titolo_lavoro", ""))
        return True

    riusciti = [prova(a) for a in aree_oggi]
    # Se un'area di oggi non ha storie coperte da 2 testate, ripiego sulle altre aree (fino a TEMI_AL_GIORNO)
    if sum(riusciti) < config.TEMI_AL_GIORNO:
        provate = set(aree_oggi)
        for area in ["gaming", "tecnologia", "ai", "motori"]:
            if len(temi) >= config.TEMI_AL_GIORNO:
                break
            if area in provate:
                continue
            print(f"[palinsesto] ripiego su '{area}'")
            prova(area)

    # Il Contraddittorio va al tema più divisivo del giorno
    dibattito = max(temi, key=lambda t: t.get("divisivo", 0), default=None)

    nuove, scaletta = [], []
    for tema in temi:
        fonti = agenti.fact_check(tema, per_id, agenti.minimo_testate(tema.get("_area")))
        if not fonti:
            if tema is dibattito:
                dibattito = None
            continue
        art = agenti.redattore(tema, fonti)
        verifica = agenti.critico(art, fonti)
        # Fino a due riscritture: il 12/12/2026 tutte e 3 le bozze avevano
        # ancora una nota del Critico dopo la prima, e nessun articolo è uscito.
        for _ in range(2):
            if verifica.get("ok", False) or not verifica.get("problemi"):
                break
            print(f"[critico] riscrivo '{art.get('titolo')}'")
            art = agenti.redattore(tema, fonti, verifica["problemi"])
            verifica = agenti.critico(art, fonti)

        bozza = {
            "approvato": False,
            "scartare": False,
            "slug": slug(art.get("titolo", tema["titolo_lavoro"])),
            "titolo": art.get("titolo", tema["titolo_lavoro"]),
            "sezione": tema["sezione"],
            "rubrica": "",
            "data": OGGI.strftime("%Y-%m-%d"),
            "sommario": art.get("sommario", ""),
            "testo": art.get("testo", []),
            "fonti": [{"nome": f"{f['testata']}: {f['titolo']}", "url": f["url"]} for f in fonti],
            "nota_critico": verifica.get("problemi", []),
            "domande_live": art.get("domande_live", []),
            "acquisto": acquisto_pulito(art.get("acquisto")),
        }
        if tema is dibattito:
            c = agenti.contraddittorio(tema, fonti)
            bozza.update(rubrica="contraddittorio", domanda=c["domanda"], tesi=c["tesi"], antitesi=c["antitesi"])
        nuove.append(bozza)
        scaletta.append(bozza)

    if not nuove:
        print("Nessun tema ha superato il fact-check oggi.")
        return

    esistenti = leggi(BOZZE)
    slugs = {b["slug"] for b in esistenti}
    esistenti = [b for b in nuove if b["slug"] not in slugs] + esistenti
    BOZZE.parent.mkdir(exist_ok=True)
    BOZZE.write_text(json.dumps(esistenti, ensure_ascii=False, indent=2), encoding="utf-8")
    (RADICE / "bozze" / "nuove.json").write_text(json.dumps(nuove, ensure_ascii=False, indent=2), encoding="utf-8")

    righe = [f"# Scaletta del {OGGI.strftime('%d/%m/%Y')}\n"]
    for i, b in enumerate(scaletta, 1):
        righe.append(f"## {i}. {b['titolo']}\n\n{b['sommario']}\n")
        if b.get("domanda"):
            righe.append(f"**Il Contraddittorio:** {b['domanda']}\n")
        righe += [f"- {d}" for d in b["domande_live"]]
        if b["nota_critico"]:
            righe.append("\n> Da verificare: " + "; ".join(b["nota_critico"]))
        righe.append("\nFonti: " + ", ".join(f"[{f['nome'].split(':')[0]}]({f['url']})" for f in b["fonti"]) + "\n")
    (RADICE / "bozze" / f"scaletta-{OGGI.strftime('%Y-%m-%d')}.md").write_text("\n".join(righe), encoding="utf-8")
    print(f"Fatto: {len(nuove)} bozze pronte da approvare.")


if __name__ == "__main__":
    main()
