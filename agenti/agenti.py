"""Gli agenti della redazione. Ognuno ha un compito solo."""
import json

import config
from llm import chiedi

REGOLE = """Fai parte della redazione AI del sito davidedurazzi.it, che parla SOLO di tecnologia, intelligenza artificiale, videogiochi e tecnologia per l'auto (motori).
Regole che non puoi violare:
- Usa SOLO le informazioni presenti nelle notizie fornite. Non inventare dati, cifre, nomi, date o citazioni.
- Non copiare frasi dalle fonti: riformula sempre con parole tue.
- Attribuisci i fatti alla testata ("secondo ANSA...") quando non sono certi o sono contestati.
- Nessuna accusa a persone che non sia riportata dalle fonti, e sempre attribuita.
- Mai storie di politica, partiti, elezioni, cronaca nera o giudiziaria, incidenti stradali: non sono temi del sito, scartale sempre.
- Italiano semplice e diretto, adatto a chi ascolta una diretta.
- Rispondi SOLO con JSON valido nel formato richiesto."""


def _fonti_testo(notizie: list[dict]) -> str:
    return "\n".join(f"[{n['id']}] {n['testata']} | {n['titolo']} | {n['sommario']}" for n in notizie)


def minimo_testate(area: str | None) -> int:
    """Quante testate diverse servono per pubblicare: 1 per tech/AI/gaming, 2 per il resto."""
    return 1 if area in config.AREE_FONTE_UNICA else config.MIN_TESTATE


def scout(notizie: list[dict], area: str, sezioni: list[str], esclusi: list[str]) -> dict | None:
    """Sceglie IL tema migliore per un'area del palinsesto."""
    if not notizie:
        return None
    gia = ("\nNon scegliere storie già trattate (oggi o nei giorni scorsi): " + "; ".join(esclusi)) if esclusi else ""
    if minimo_testate(area) <= 1:
        regola_fonti = ('Negli "ids" metti le notizie che parlano della storia scelta: ne basta una, '
                        'ma se più testate ne parlano mettile tutte. Preferisci storie concrete (uscite, annunci, dati) '
                        'a offerte e promozioni. Rispondi {"tema": null} solo se non c\'è nessuna notizia adatta.')
    else:
        regola_fonti = ('OBBLIGATORIO: negli "ids" metti notizie di ALMENO 2 testate diverse (la testata è il secondo campo '
                        'di ogni riga) che parlano della stessa storia.\nSe nessuna storia è coperta da 2 testate, rispondi {"tema": null}.')
    
    prompt = f"""Sei lo SCOUT. Scegli UN solo tema per una diretta, nell'area: {config.NOMI_AREE.get(area, area)}.
Criteri: interesse per il pubblico generalista, impatto sulla vita delle persone, potenziale di discussione in chat.
{regola_fonti}{gia}

Sezione: scegli tra {", ".join(sezioni)}.
"divisivo": da 1 a 10, quanto la storia divide le opinioni (serve per scegliere Il Contraddittorio).

Formato:
{{"tema":{{"titolo_lavoro":"...","sezione":"...","perche":"una frase","ids":["n1","n7"],"divisivo":7}}}}

NOTIZIE:
{_fonti_testo(notizie)}"""

    try:
        r = chiedi(REGOLE, prompt)
        tema = r.get("tema") if isinstance(r, dict) else None
        if not tema:
            print(f"[scout] risposta senza tema per '{area}': {str(r)[:200]}")
            _diagnosi_sovrapposizioni(notizie)
        return tema
    except Exception as e:
        print(f"[scout] Errore durante la chiamata LLM: {e}")
        return None


def _parole(titolo: str) -> set[str]:
    import re
    return {p for p in re.findall(r"[a-z0-9àèéìòù]{5,}", titolo.lower())}


def _diagnosi_sovrapposizioni(notizie: list[dict]) -> None:
    """Solo per il log: titoli di testate diverse che condividono parole significative."""
    coppie = []
    for i, x in enumerate(notizie):
        for y in notizie[i + 1:]:
            if x["testata"] == y["testata"]:
                continue
            comuni = _parole(x["titolo"]) & _parole(y["titolo"])
            if len(comuni) >= 2:
                coppie.append((len(comuni), x, y, sorted(comuni)))
    coppie.sort(key=lambda c: -c[0])
    print(f"[diagnosi] {len(coppie)} coppie di titoli simili tra testate diverse")
    for n, x, y, c in coppie[:4]:
        print(f"[diagnosi]  {x['testata']}: {x['titolo'][:70]} || {y['testata']}: {y['titolo'][:70]} ({', '.join(c)})")


def fact_check(tema: dict, per_id: dict, minimo: int | None = None) -> list[dict] | None:
    """Controllo deterministico: il tema passa solo con abbastanza testate diverse."""
    minimo = config.MIN_TESTATE if minimo is None else minimo
    fonti = [per_id[i] for i in tema.get("ids", []) if i in per_id]
    testate = {f["testata"] for f in fonti}
    if not fonti or len(testate) < minimo:
        print(f"[fact-check] scartato '{tema.get('titolo_lavoro')}': testate {sorted(testate)}")
        return None
    return fonti


def redattore(tema: dict, fonti: list[dict], problemi: list[str] | None = None) -> dict:
    correzioni = ""
    if problemi:
        correzioni = "\nUna bozza precedente aveva questi problemi, evitali:\n- " + "\n- ".join(problemi)
    testate = sorted({f["testata"] for f in fonti})
    una_fonte = (f'\nHai una sola fonte: attribuisci i fatti principali a lei ("secondo {testate[0]}") e non presentarli come certi.'
                 if len(testate) == 1 else "")
    
    prompt = f"""Sei il REDATTORE. Scrivi un articolo breve sul tema "{tema['titolo_lavoro']}".
Struttura: cosa è successo, perché conta per le persone, cosa resta da capire.
REGOLA PIÙ IMPORTANTE: scrivi SOLO fatti che sono scritti nelle notizie qui sotto. Niente vantaggi, conseguenze, esiti, generi o dettagli tecnici aggiunti da te, anche se ti sembrano ovvi. "Perché conta" e "cosa resta da capire" devono stare in ciò che dicono le fonti: se le fonti non lo dicono, salta quella parte senza commentarla: mai frasi come "non è stato specificato", "la fonte non fornisce dettagli" o "non è ancora noto". Meglio un articolo più corto che una frase non verificabile.{correzioni}{una_fonte}

Formato:
{{"titolo":"max 90 caratteri","sommario":"1-2 frasi","testo":["3-5 paragrafi brevi"],"domande_live":["3 domande da porre al pubblico in diretta"],"acquisto":{{"tipo":"gioco|prodotto|nessuno","nome":"..."}}}}

Campo "acquisto": se l'articolo parla soprattutto di UN videogioco preciso metti tipo "gioco" e il nome esatto del gioco; se parla di UN prodotto tech preciso che si compra (telefono, cuffie, console, accessorio, anche accessori per l'auto come dashcam, caricatori o supporti) metti tipo "prodotto" e nome e modello esatti. Un'automobile non è un prodotto da comprare online: in quel caso tipo "nessuno". In tutti gli altri casi (aziende, leggi, servizi, notizie generali) metti tipo "nessuno" e nome vuoto. Mai inventare nomi che non sono nelle notizie.

NOTIZIE:
{_fonti_testo(fonti)}"""

    return chiedi(REGOLE, prompt)


def critico(articolo: dict, fonti: list[dict]) -> dict:
    prompt = f"""Sei il CRITICO / FACT-CHECKER. Confronta l'articolo con le notizie.
Segnala: affermazioni non presenti nelle fonti, cifre o nomi sbagliati, toni di parte, frasi copiate, accuse non attribuite.

Formato: {{"ok":true,"problemi":["..."]}}

ARTICOLO:
{json.dumps(articolo, ensure_ascii=False)}

NOTIZIE:
{_fonti_testo(fonti)}"""

    return chiedi(REGOLE, prompt, temperatura=0.1)


def contraddittorio(tema: dict, fonti: list[dict]) -> dict:
    """Moderatore pone la domanda, due agenti si schierano, il moderatore bilancia."""
    base = _fonti_testo(fonti)
    
    # 1. Domanda del moderatore
    res_mod = chiedi(REGOLE, f"""Sei il MODERATORE. Formula UNA domanda secca e neutra (risposta Sì/No) sul tema "{tema['titolo_lavoro']}",
che divida davvero le opinioni e riguardi la vita delle persone. Formato: {{"domanda":"..."}}

NOTIZIE:
{base}""")
    q = res_mod.get("domanda", "") if isinstance(res_mod, dict) else ""

    # 2. Tesi e Antitesi
    def lato(pos: str):
        return chiedi(REGOLE, f"""Sei l'agente che sostiene il {pos} alla domanda: "{q}".
Porta i 3 argomenti più forti e onesti per questa posizione, basati sui fatti delle notizie o su ragionamenti generali chiari.
Niente attacchi a persone, niente dati inventati. Formato: {{"titolo":"{pos}","punti":["...","...","..."]}}

NOTIZIE:
{base}""", temperatura=0.7)

    tesi = lato("Sì")
    antitesi = lato("No")

    # 3. Bilanciamento
    return chiedi(REGOLE, f"""Sei il MODERATORE. Controlla che il confronto sia equilibrato: stessa forza e lunghezza dei due lati,
domanda neutra, nessun argomento falso o offensivo. Correggi dove serve senza cambiare le posizioni.
Formato: {{"domanda":"...","tesi":{{"titolo":"Sì","punti":[...]}},"antitesi":{{"titolo":"No","punti":[...]}}

DOMANDA: {q}
TESI: {json.dumps(tesi, ensure_ascii=False)}
ANTITESI: {json.dumps(antitesi, ensure_ascii=False)}""", temperatura=0.2)
