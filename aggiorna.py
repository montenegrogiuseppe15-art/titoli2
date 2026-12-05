import base64
import hashlib
import json
import math
import os
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

# ----------------------------------------------------------------------------
# PORTAFOGLIO
# Una voce per titolo:
#   nome       = come vuoi vederlo nella pagina
#   ticker     = codice su Yahoo Finance
#   carico     = valore di carico TOTALE delle azioni che possiedi, in euro
#                (commissioni comprese)
#   valuta     = valuta in cui il titolo e' quotato (EUR o USD)
#   movimenti  = acquisti (quantita positiva) e vendite (quantita negativa) con la data.
#                Un ordine con data futura e' "in arrivo": non conta finche' non viene assegnato;
#                in quel caso indica anche il "costo" dell'ordine.
#   vincoli    = (facoltativo) azioni bloccate fino a una certa data, es. titoli PEE
# ----------------------------------------------------------------------------
PORTAFOGLIO_BASE = [
    {"nome": "Mondadori", "ticker": "MN.MI", "carico": 92.40, "valuta": "EUR",
     "movimenti": [{"data": "2026-08-13", "quantita": 40}]},
    {"nome": "Bending Spoons", "ticker": "BSP", "carico": 345.72, "valuta": "USD",
     "movimenti": [{"data": "2026-07-05", "quantita": 10}]},
    {"nome": "Realty Income", "ticker": "O", "carico": 116.13, "valuta": "USD",
     "movimenti": [{"data": "2025-05-20", "quantita": 2}]},
    {"nome": "Maire", "ticker": "MAIRE.MI", "carico": 55.50, "valuta": "EUR",
     "movimenti": [{"data": "2025-05-21", "quantita": 10},
                   {"data": "2026-04-29", "quantita": -5}]},
    {"nome": "Terna", "ticker": "TRN.MI", "carico": 48.22, "valuta": "EUR",
     "movimenti": [{"data": "2025-08-01", "quantita": 5}]},
    {"nome": "Moncler", "ticker": "MONC.MI", "carico": 52.87, "valuta": "EUR",
     "movimenti": [{"data": "2025-08-01", "quantita": 1}]},
    # Carico = 32,60 (5 azioni il 18/03) + 15 x 6,3467 = 95,20 (15 azioni il 03/12/2026) = 127,80 euro
    {"nome": "Intesa Sanpaolo", "ticker": "ISP.MI", "carico": 127.80, "valuta": "EUR",
     "movimenti": [{"data": "2026-03-18", "quantita": 5},
                   {"data": "2026-12-03", "quantita": 15}]},
    {"nome": "Stellantis", "ticker": "STLAM.MI", "carico": 44.06, "valuta": "EUR",
     "movimenti": [{"data": "2026-02-10", "quantita": 5}]},
    # Titoli PEE: per ogni azione acquistata ne e' stata regalata una.
    # Carico = 4 x 282,05 + 4 x 164,91 = 1787,84 euro per le prime 16 azioni.
    # Ordine prenotato per il 14/12/2026: 8 azioni (4 pagate 187,60 = 750,40 euro + 4 regalate),
    # bloccate per tre anni. Carico totale = 1787,84 + 750,40 = 2538,24 euro.
    {"nome": "EssilorLuxottica", "ticker": "EL.PA", "carico": 2538.24, "valuta": "EUR",
     "movimenti": [{"data": "2023-12-05", "quantita": 8},
                   {"data": "2025-04-16", "quantita": 8},
                   {"data": "2026-12-14", "quantita": 8, "costo": 750.40}],
     "vincoli": [{"quantita": 8, "fino_al": "2028-04-17"},
                 {"quantita": 8, "fino_al": "2026-12-05"},
                 {"quantita": 8, "fino_al": "2029-12-14"}]},
]

# ----------------------------------------------------------------------------
# WATCHLIST: titoli da tenere d'occhio. Per aggiungerne uno basta una riga.
#   nota = perche' e' in lista
# ----------------------------------------------------------------------------
WATCHLIST_BASE = [
    {"nome": "Enel", "ticker": "ENEL.MI", "valuta": "EUR",
     "nota": "Utility con profilo difensivo e dividendo ricorrente: nel portafoglio hai solo Terna."},
    {"nome": "Eni", "ticker": "ENI.MI", "valuta": "EUR",
     "nota": "Energia, settore che non hai. Dividendo alto ma legato al prezzo del petrolio."},
    {"nome": "Poste Italiane", "ticker": "PST.MI", "valuta": "EUR",
     "nota": "Servizi postali, finanziari e assicurativi: un modello diverso da quello di Intesa."},
    {"nome": "Snam", "ticker": "SRG.MI", "valuta": "EUR",
     "nota": "Infrastrutture del gas, profilo simile a Terna: il dividendo è il motivo principale."},
    {"nome": "Generali", "ticker": "G.MI", "valuta": "EUR",
     "nota": "Assicurazioni, un settore che non hai, con dividendo ricorrente."},
    {"nome": "UniCredit", "ticker": "UCG.MI", "valuta": "EUR",
     "nota": "Banca come Intesa: utile per confrontare i due grandi titoli del settore."},
    {"nome": "Ferrari", "ticker": "RACE.MI", "valuta": "EUR",
     "nota": "Lusso e crescita, come Moncler ed EssilorLuxottica; dividendo basso."},
    {"nome": "iShares MSCI World (ETF)", "ticker": "SWDA.MI", "valuta": "EUR",
     "nota": "ETF azionario globale: serve da metro di confronto per il tuo portafoglio."},
]

# ----------------------------------------------------------------------------
# WATCHLIST AI, AGGIORNATA IN AUTOMATICO
# A ogni aggiornamento lo script analizza tutti i titoli di questo elenco e tiene
# in pagina i N_AI con la migliore performance a 6 mesi. E' un criterio meccanico
# (momentum), non una raccomandazione. Per aggiungere un titolo al "bacino" basta
# una riga: valuta USD per i titoli quotati negli Stati Uniti, EUR per quelli europei.
# ----------------------------------------------------------------------------
N_AI = 6
OBIETTIVO_BASE = 50   # euro netti al mese di dividendi
AI_UNIVERSO = [
    {"nome": "NVIDIA", "ticker": "NVDA", "valuta": "USD", "nota": "Chip e acceleratori per l'AI: il fornitore di riferimento dei data center."},
    {"nome": "Microsoft", "ticker": "MSFT", "valuta": "USD", "nota": "Cloud Azure e partnership con OpenAI."},
    {"nome": "Alphabet", "ticker": "GOOGL", "valuta": "USD", "nota": "Modelli Gemini, cloud e chip propri per l'AI."},
    {"nome": "Amazon", "ticker": "AMZN", "valuta": "USD", "nota": "Cloud AWS e chip propri per l'addestramento dei modelli."},
    {"nome": "Meta Platforms", "ticker": "META", "valuta": "USD", "nota": "Investe molto in modelli aperti e infrastrutture AI."},
    {"nome": "Broadcom", "ticker": "AVGO", "valuta": "USD", "nota": "Chip personalizzati e reti per i data center AI."},
    {"nome": "AMD", "ticker": "AMD", "valuta": "USD", "nota": "Alternativa ai chip NVIDIA per l'AI nei data center."},
    {"nome": "TSMC", "ticker": "TSM", "valuta": "USD", "nota": "Produce la maggior parte dei chip AI avanzati (titolo ADR)."},
    {"nome": "Oracle", "ticker": "ORCL", "valuta": "USD", "nota": "Cloud e database, con grandi contratti per capacita' AI."},
    {"nome": "Palantir", "ticker": "PLTR", "valuta": "USD", "nota": "Software di analisi dati e AI per aziende e governi."},
    {"nome": "Micron", "ticker": "MU", "valuta": "USD", "nota": "Memorie ad alta banda necessarie ai chip AI."},
    {"nome": "Arm Holdings", "ticker": "ARM", "valuta": "USD", "nota": "Architetture di processori usate in molti chip AI."},
    {"nome": "ASML", "ticker": "ASML", "valuta": "USD", "nota": "Macchine per produrre chip avanzati (titolo ADR in dollari)."},
    {"nome": "ServiceNow", "ticker": "NOW", "valuta": "USD", "nota": "Software aziendale con funzioni di AI integrate."},
    {"nome": "Snowflake", "ticker": "SNOW", "valuta": "USD", "nota": "Piattaforma dati per applicazioni di AI."},
    {"nome": "Infineon", "ticker": "IFX.DE", "valuta": "EUR", "nota": "Semiconduttori di potenza per i data center (quotata in euro)."},
]

# ----------------------------------------------------------------------------
# WATCHLIST DIVIDENDI, AGGIORNATA IN AUTOMATICO
# Tra questi titoli (che non hai gia' in portafoglio) tiene i N_DIV con il
# rendimento da dividendo piu' alto, ma solo tra il 2,5% e il 10%: oltre il 10% il
# dividendo e' spesso a rischio e il titolo viene scartato.
# ----------------------------------------------------------------------------
N_DIV = 8
DIV_MIN, DIV_MAX = 2.5, 10.0
DIV_UNIVERSO = [
    {"nome": "Enel", "ticker": "ENEL.MI", "valuta": "EUR", "nota": "Utility italiana, dividendo ricorrente."},
    {"nome": "Eni", "ticker": "ENI.MI", "valuta": "EUR", "nota": "Energia: dividendo alto ma legato al petrolio."},
    {"nome": "Snam", "ticker": "SRG.MI", "valuta": "EUR", "nota": "Infrastrutture del gas, titolo da dividendo."},
    {"nome": "Italgas", "ticker": "IG.MI", "valuta": "EUR", "nota": "Distribuzione del gas, attivita' regolata."},
    {"nome": "A2A", "ticker": "A2A.MI", "valuta": "EUR", "nota": "Multiutility lombarda."},
    {"nome": "Hera", "ticker": "HER.MI", "valuta": "EUR", "nota": "Multiutility dell'Emilia-Romagna."},
    {"nome": "Poste Italiane", "ticker": "PST.MI", "valuta": "EUR", "nota": "Servizi postali, finanziari e assicurativi."},
    {"nome": "Generali", "ticker": "G.MI", "valuta": "EUR", "nota": "Assicurazioni, dividendo ricorrente."},
    {"nome": "UniCredit", "ticker": "UCG.MI", "valuta": "EUR", "nota": "Banca, dividendo e riacquisto di azioni proprie."},
    {"nome": "Banco BPM", "ticker": "BAMI.MI", "valuta": "EUR", "nota": "Banca italiana con dividendo alto."},
    {"nome": "BPER Banca", "ticker": "BPE.MI", "valuta": "EUR", "nota": "Banca italiana con dividendo alto."},
    {"nome": "Banca Mediolanum", "ticker": "BMED.MI", "valuta": "EUR", "nota": "Banca e risparmio gestito."},
    {"nome": "Azimut", "ticker": "AZM.MI", "valuta": "EUR", "nota": "Gestione del risparmio, dividendo alto."},
    {"nome": "Allianz", "ticker": "ALV.DE", "valuta": "EUR", "nota": "Assicurazioni tedesche, titolo da dividendo."},
    {"nome": "TotalEnergies", "ticker": "TTE.PA", "valuta": "EUR", "nota": "Energia francese con dividendo trimestrale."},
    {"nome": "Coca-Cola", "ticker": "KO", "valuta": "USD", "nota": "Dividendo in crescita da decenni."},
    {"nome": "PepsiCo", "ticker": "PEP", "valuta": "USD", "nota": "Bevande e snack, dividendo trimestrale."},
    {"nome": "Johnson & Johnson", "ticker": "JNJ", "valuta": "USD", "nota": "Sanita', dividendo in crescita da decenni."},
    {"nome": "Verizon", "ticker": "VZ", "valuta": "USD", "nota": "Telecomunicazioni USA, dividendo alto."},
    {"nome": "AT&T", "ticker": "T", "valuta": "USD", "nota": "Telecomunicazioni USA."},
    {"nome": "STAG Industrial", "ticker": "STAG", "valuta": "USD", "nota": "Immobili logistici: ora paga ogni trimestre."},
    {"nome": "Agree Realty", "ticker": "ADC", "valuta": "USD", "nota": "Immobili commerciali: paga ogni mese."},
    {"nome": "Main Street Capital", "ticker": "MAIN", "valuta": "USD", "nota": "Finanziamento alle piccole imprese: paga ogni mese."},
]

# ETF a distribuzione mensile, sempre in lista (dal meno al piu' rischioso).
# I codici Yahoo sono da verificare: se uno non funziona la scheda mostra "dati non disponibili".
ETF_MENSILI = [
    {"nome": "Vanguard Eurozone Government Bond", "ticker": "VETY.MI", "valuta": "EUR", "nota": "ETF su titoli di Stato eurozona, distribuzione mensile. Costo 0,07%. Rendimento basso, rischio basso."},
    {"nome": "Vanguard USD Treasury Bond", "ticker": "VUTY.MI", "valuta": "EUR", "nota": "ETF su titoli di Stato USA, distribuzione mensile. Costo 0,07%. Esposto al cambio euro-dollaro."},
    {"nome": "Vanguard USD Corporate Bond", "ticker": "VUCP.MI", "valuta": "EUR", "nota": "ETF su obbligazioni di aziende USA, distribuzione mensile. Costo 0,09%. Esposto al cambio."},
    {"nome": "PIMCO US Dollar Short Maturity", "ticker": "MINT.L", "valuta": "USD", "nota": "ETF su obbligazioni a breve scadenza, distribuzione mensile. Costo 0,35%. In dollari."},
    {"nome": "iShares USD Emerging Markets Bond EUR Hedged", "ticker": "EMBE.MI", "valuta": "EUR", "nota": "ETF su obbligazioni di Paesi emergenti, coperto dal cambio. Costo 0,50%. Rischio medio."},
]

SOGLIA_DIVIDENDO_ALTO = 6.0   # rendimento annuo in % considerato alto
ALIQUOTA_STIMATA = 0.26       # trattenuta stimata sui dividendi (solo per la stima del netto)

SETTORI = {
    "Utilities": "Servizi di pubblica utilità",
    "Energy": "Energia",
    "Financial Services": "Finanza",
    "Consumer Cyclical": "Beni di consumo ciclici",
    "Consumer Defensive": "Beni di consumo difensivi",
    "Healthcare": "Sanità",
    "Industrials": "Industria",
    "Technology": "Tecnologia",
    "Communication Services": "Comunicazioni",
    "Real Estate": "Immobiliare",
    "Basic Materials": "Materiali di base",
}


# ----------------------------------------------------------------------------
# PASSWORD: se nei "Secrets" del repository esiste PASSWORD_PORTAFOGLIO, dati.json e
# portafoglio.json vengono salvati cifrati (AES-256) e si leggono solo con la password.
# ----------------------------------------------------------------------------
PASSWORD = os.environ.get("PASSWORD_PORTAFOGLIO", "")
ITERAZIONI = 200000


def _chiave(salt):
    return hashlib.pbkdf2_hmac("sha256", PASSWORD.encode("utf-8"), salt, ITERAZIONI, 32)


def cifra(obj):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_chiave(salt)).encrypt(iv, json.dumps(obj, ensure_ascii=False).encode("utf-8"), None)
    b = lambda x: base64.b64encode(x).decode()
    return {"v": 1, "salt": b(salt), "iv": b(iv), "ct": b(ct)}


def decifra(w):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not PASSWORD:
        raise SystemExit("Il file e' cifrato ma manca il secret PASSWORD_PORTAFOGLIO.")
    d = lambda x: base64.b64decode(x)
    return json.loads(AESGCM(_chiave(d(w["salt"]))).decrypt(d(w["iv"]), d(w["ct"]), None).decode("utf-8"))


def leggi_json(percorso):
    with open(percorso, encoding="utf-8") as f:
        o = json.load(f)
    return (decifra(o), True) if isinstance(o, dict) and "ct" in o else (o, False)


def scrivi_json(percorso, obj):
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(cifra(obj) if PASSWORD else obj, f, ensure_ascii=False, indent=None if PASSWORD else 1)


def carica_config():
    """Legge portafoglio.json (modificabile dalla pagina); se manca usa gli elenchi qui sopra."""
    try:
        c, cifrato = leggi_json("portafoglio.json")
        if PASSWORD and not cifrato:
            scrivi_json("portafoglio.json", c)   # lo metto sotto password
    except FileNotFoundError:
        c = {}
    return (c.get("portafoglio", PORTAFOGLIO_BASE),
            c.get("watchlist", WATCHLIST_BASE),
            float(c.get("obiettivo_mensile", OBIETTIVO_BASE)))


def data(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def fmt(d):
    return d.strftime("%d/%m/%Y")


def stesso_giorno_anno_dopo(g):
    try:
        return g.replace(year=g.year + 1)
    except ValueError:  # 29 febbraio
        return g + timedelta(days=365)


def rsi14(chiusure):
    delta = chiusure.diff()
    guadagni = delta.clip(lower=0).rolling(14).mean().iloc[-1]
    perdite = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
    if perdite == 0:
        return 100.0
    return float(100 - 100 / (1 + guadagni / perdite))


def cambio_eur_usd():
    dati = yf.Ticker("EURUSD=X").history(period="5d")["Close"].dropna()
    return float(dati.iloc[-1])


def scarica_prezzi(tk):
    chiusure = tk.history(period="2y")["Close"].dropna()
    if len(chiusure) < 20:
        raise ValueError("dati di prezzo insufficienti")
    return chiusure


def leggi_dividendi(tk):
    div = tk.dividends
    if div is None or len(div) == 0:
        return pd.Series(dtype=float)
    div = div.copy()
    div.index = pd.to_datetime(div.index).tz_localize(None)
    return div


def variazione(chiusure, giorni):
    if len(chiusure) <= giorni:
        return None
    return round((float(chiusure.iloc[-1]) / float(chiusure.iloc[-1 - giorni]) - 1) * 100, 1)


def fondamentali(tk, cambio, prezzo_loc):
    try:
        info = tk.info or {}
    except Exception:
        info = {}

    def num(k):
        v = info.get(k)
        return float(v) if isinstance(v, (int, float)) and v == v else None

    pe, pe_atteso, payout = num("trailingPE"), num("forwardPE"), num("payoutRatio")
    cap, target = num("marketCap"), num("targetMeanPrice")
    t_min, t_max, n_an = num("targetLowPrice"), num("targetHighPrice"), num("numberOfAnalystOpinions")
    giudizio = info.get("recommendationKey")
    settore = info.get("sector")
    return {
        "pe": round(pe, 1) if pe else None,
        "pe_atteso": round(pe_atteso, 1) if pe_atteso else None,
        "payout": round(payout * 100) if payout else None,
        "cap_mld": round(cap / cambio / 1e9, 1) if cap else None,
        "settore": SETTORI.get(settore, settore),
        "target": round(target / cambio, 2) if target else None,
        "upside": round((target / prezzo_loc - 1) * 100, 1) if target and prezzo_loc else None,
        "target_min": round(t_min / cambio, 2) if t_min else None,
        "target_max": round(t_max / cambio, 2) if t_max else None,
        "n_analisti": int(n_an) if n_an else None,
        "giudizio": giudizio if giudizio and giudizio != "none" else None,
    }


def indicatori(tk, chiusure, cambio, div, con_fond=True):
    """Prezzo, indicatori tecnici, segnale e fondamentali: servono sia per il portafoglio sia per la watchlist."""
    prezzo_loc = float(chiusure.iloc[-1])
    prec_loc = float(chiusure.iloc[-2])
    ma50 = float(chiusure.tail(50).mean())
    rsi = rsi14(chiusure)

    ttm_loc = 0.0
    ultimo_stacco = None
    ultimo_importo = None
    if len(div) > 0:
        limite = pd.Timestamp.now() - pd.Timedelta(days=365)
        ttm_loc = float(div[div.index > limite].sum())
        ultimo_stacco = fmt(div.index[-1])
        ultimo_importo = float(div.iloc[-1]) / cambio
    rend_div = ttm_loc / prezzo_loc * 100 if prezzo_loc else 0.0

    punti = 0
    motivi = []
    if len(chiusure) >= 200:
        ma200 = float(chiusure.tail(200).mean())
        if ma50 > ma200:
            punti += 1
            motivi.append("Trend positivo: media a 50 giorni sopra la 200")
        else:
            punti -= 1
            motivi.append("Trend negativo: media a 50 giorni sotto la 200")
    else:
        ma200 = None
        motivi.append(
            f"Trend non valutabile: storico di soli {len(chiusure)} giorni (ne servono 200)"
        )
    if rsi < 30:
        punti += 1
        motivi.append(f"RSI {rsi:.0f}: ipervenduto")
    elif rsi > 70:
        punti -= 1
        motivi.append(f"RSI {rsi:.0f}: ipercomprato")
    else:
        motivi.append(f"RSI {rsi:.0f}: neutro")
    if rend_div >= SOGLIA_DIVIDENDO_ALTO:
        punti += 1
        motivi.append(f"Rendimento da dividendo alto: {rend_div:.1f}%")
    elif rend_div > 0:
        motivi.append(f"Rendimento da dividendo: {rend_div:.1f}%")
    else:
        motivi.append("Nessun dividendo negli ultimi 12 mesi")
    verdetto = "COMPRA" if punti >= 2 else "VENDI" if punti <= -2 else "TIENI"

    # Performance, volatilita' e perdita massima
    anno = chiusure.index[-1].year
    prima = chiusure[chiusure.index.year < anno]
    ytd = round((prezzo_loc / float(prima.iloc[-1]) - 1) * 100, 1) if len(prima) else None
    ultimo_anno = chiusure.tail(253)
    rendimenti = ultimo_anno.pct_change().dropna()
    vol = round(float(rendimenti.std() * math.sqrt(252) * 100), 1) if len(rendimenti) > 20 else None
    a52 = chiusure.tail(252)
    max52, min52 = float(a52.max()), float(a52.min())
    drawdown = round(float((a52 / a52.cummax() - 1).min() * 100), 1)

    def serie(s):
        return [None if pd.isna(v) else round(float(v) / cambio, 3) for v in s]

    return {
        "prezzo": round(prezzo_loc / cambio, 3),
        "variazione": round((prezzo_loc / prec_loc - 1) * 100, 2),
        "min52": round(min52 / cambio, 3),
        "max52": round(max52 / cambio, 3),
        "dist_max": round((prezzo_loc / max52 - 1) * 100, 1),
        "dist_min": round((prezzo_loc / min52 - 1) * 100, 1),
        "perf": {"1m": variazione(chiusure, 21), "3m": variazione(chiusure, 63),
                 "6m": variazione(chiusure, 126), "1a": variazione(chiusure, 252), "ytd": ytd},
        "volatilita": vol,
        "drawdown": drawdown,
        "storico": {
            "date": [d.strftime("%Y-%m-%d") for d in chiusure.index[-130:]],
            "prezzi": serie(chiusure.tail(130)),
            "ma50": serie(chiusure.rolling(50).mean().tail(130)),
            "ma200": serie(chiusure.rolling(200).mean().tail(130)),
        },
        "ma50": round(ma50 / cambio, 3),
        "ma200": round(ma200 / cambio, 3) if ma200 else None,
        "rsi": round(rsi, 1),
        "rend_div": round(rend_div, 2),
        "ultimo_stacco": ultimo_stacco,
        "ultimo_importo": round(ultimo_importo, 4) if ultimo_importo else None,
        "fondamentali": fondamentali(tk, cambio, prezzo_loc) if con_fond else {},
        "verdetto": verdetto,
        "punti": punti,
        "motivi": motivi,
    }


def analizza(t, fx):
    tk = yf.Ticker(t["ticker"])
    chiusure = scarica_prezzi(tk)
    cambio = fx if t["valuta"] == "USD" else 1.0
    div = leggi_dividendi(tk)
    base = indicatori(tk, chiusure, cambio, div)

    oggi = datetime.now().date()
    movimenti = sorted(
        [{"data": data(m["data"]), "quantita": m["quantita"], "costo": m.get("costo", 0)}
         for m in t["movimenti"]],
        key=lambda m: m["data"],
    )
    # Gli ordini con data futura (prenotati) non contano finche' non vengono assegnati
    q = sum(m["quantita"] for m in movimenti if m["data"] <= oggi)
    carico = t["carico"] - sum(m["costo"] for m in movimenti if m["data"] > oggi)
    valore = base["prezzo"] * q
    guadagno = valore - carico

    # Dividendi incassati (storico) e dividendi attesi nei prossimi 12 mesi
    storici = []
    futuri = []
    for ex, importo in div.items():
        giorno = ex.date()
        per_azione = float(importo) / cambio
        azioni = sum(m["quantita"] for m in movimenti if m["data"] < giorno and m["data"] <= oggi)
        if azioni > 0 and giorno <= oggi:
            storici.append({"iso": giorno.isoformat(), "data": fmt(giorno), "azioni": azioni,
                            "per_azione": round(per_azione, 4), "lordo": round(per_azione * azioni, 2)})
        # stima: stesso stacco dell'anno scorso, spostato avanti di un anno
        prossimo = stesso_giorno_anno_dopo(giorno)
        if oggi < prossimo <= oggi + timedelta(days=365):
            azioni_f = sum(m["quantita"] for m in movimenti if m["data"] < prossimo)
            if azioni_f > 0:
                futuri.append({"iso": prossimo.isoformat(), "data": fmt(prossimo), "azioni": azioni_f,
                               "per_azione": round(per_azione, 4), "lordo": round(per_azione * azioni_f, 2)})
    futuri.sort(key=lambda d: d["iso"])

    vincoli = []
    for v in sorted(t.get("vincoli", []), key=lambda v: v["fino_al"]):
        scadenza = data(v["fino_al"])
        if scadenza > oggi:
            vincoli.append({"quantita": v["quantita"], "fino_al": fmt(scadenza)})

    primo = min((m["data"] for m in movimenti if m["data"] <= oggi), default=None)

    out = dict(base)
    out.update({
        "nome": t["nome"],
        "ticker": t["ticker"],
        "quantita": q,
        "movimenti": [{"data": fmt(m["data"]), "quantita": m["quantita"],
                       "in_attesa": m["data"] > oggi} for m in movimenti],
        "primo_acquisto": primo.isoformat() if primo else None,
        "valore": round(valore, 2),
        "carico": round(carico, 2),
        "guadagno": round(guadagno, 2),
        "guadagno_pct": round(guadagno / carico * 100, 2) if carico else 0.0,
        "dividendo_annuo": round(sum(d["lordo"] for d in futuri), 2),
        "dividendi_storici": storici,
        "dividendi_futuri": futuri,
        "vincoli": vincoli,
    })
    return out


def dettagli_dividendi(div, cambio):
    """Quanto paga di dividendo in un anno, quante volte e in quali mesi."""
    recenti = div[div.index > pd.Timestamp.now() - pd.Timedelta(days=365)] if len(div) else div
    n = len(recenti)
    freq = ("mensile" if n >= 10 else "piu' volte l'anno" if n >= 5 else "trimestrale" if n >= 3
            else "semestrale" if n == 2 else "annuale" if n == 1 else "nessuno")
    return {
        "dps_12m": round(float(recenti.sum()) / cambio, 4) if n else 0.0,
        "n_pagamenti": n,
        "mesi_stacco": sorted({d.month for d in recenti.index}) if n else [],
        "frequenza": freq,
    }


def analizza_watch(t, fx, con_fond=True):
    tk = yf.Ticker(t["ticker"])
    chiusure = scarica_prezzi(tk)
    cambio = fx if t["valuta"] == "USD" else 1.0
    div = leggi_dividendi(tk)
    base = indicatori(tk, chiusure, cambio, div, con_fond)
    base.update(dettagli_dividendi(div, cambio))
    base.update({"nome": t["nome"], "ticker": t["ticker"], "nota": t.get("nota", ""),
                 "valuta": t["valuta"], "prezzo_loc": round(base["prezzo"] * cambio, 2)})
    return base


def elenco_precedente(chiave):
    """Titoli mostrati all'aggiornamento precedente (per segnalare entrate e uscite)."""
    try:
        vecchio = leggi_json("dati.json")[0].get(chiave, {}).get("elenco", [])
        return {x["ticker"]: x["nome"] for x in vecchio}
    except Exception:
        return {}


def seleziona(universo, n, chiave, punteggio, descrivi, fx, ammesso=None, escludi=()):
    """Analizza tutto l'universo e tiene i primi n per punteggio."""
    candidati, scartati = [], []
    for t in universo:
        if t["ticker"] in escludi:
            continue
        try:
            if t["valuta"] == "USD" and not fx:
                raise ValueError("cambio euro-dollaro non disponibile")
            r = analizza_watch(t, fx, con_fond=False)
        except Exception as e:
            print(f"ERRORE su {t['nome']} ({t['ticker']}): {e}")
            continue
        if ammesso and not ammesso(r):
            scartati.append(r["nome"])
            continue
        candidati.append((punteggio(r), t))
    candidati.sort(key=lambda c: c[0], reverse=True)

    precedente = elenco_precedente(chiave)
    elenco = []
    for pos, (p, t) in enumerate(candidati[:n], 1):
        try:
            r = analizza_watch(t, fx)
        except Exception as e:
            r = {"nome": t["nome"], "ticker": t["ticker"], "nota": t.get("nota", ""), "errore": str(e)}
        r["posizione"] = pos
        r["motivo"] = descrivi(pos, len(candidati), p)
        # "nuovo" solo se c'e' un elenco precedente con cui confrontare
        r["nuovo"] = bool(precedente) and t["ticker"] not in precedente
        elenco.append(r)
    attuali = {x["ticker"] for x in elenco}
    usciti = [nome for tk, nome in precedente.items() if tk not in attuali]
    return {"elenco": elenco, "usciti": usciti, "monitorati": len(candidati) + len(scartati),
            "scartati": scartati}


def riepilogo_dividendi(ok):
    elenco, futuri = [], []
    per_anno, per_titolo = {}, {}
    for x in ok:
        for d in x["dividendi_storici"]:
            elenco.append({**d, "nome": x["nome"], "ticker": x["ticker"]})
            anno = d["iso"][:4]
            per_anno[anno] = per_anno.get(anno, 0) + d["lordo"]
            per_titolo[x["nome"]] = per_titolo.get(x["nome"], 0) + d["lordo"]
        for d in x["dividendi_futuri"]:
            futuri.append({**d, "nome": x["nome"], "ticker": x["ticker"]})
    elenco.sort(key=lambda e: e["iso"], reverse=True)
    futuri.sort(key=lambda e: e["iso"])
    totale = sum(e["lordo"] for e in elenco)
    return {
        "lordo_totale": round(totale, 2),
        "netto_stimato": round(totale * (1 - ALIQUOTA_STIMATA), 2),
        "stimato_12m": round(sum(e["lordo"] for e in futuri), 2),
        "per_anno": {a: round(v, 2) for a, v in per_anno.items()},
        "per_titolo": {n: round(v, 2) for n, v in per_titolo.items()},
        "elenco": elenco,
        "futuri": futuri,
    }


def main():
    portafoglio, watchlist_cfg, obiettivo = carica_config()
    tutti = portafoglio + watchlist_cfg + AI_UNIVERSO + DIV_UNIVERSO + ETF_MENSILI
    fx = None
    if any(t.get("valuta") == "USD" for t in tutti):
        try:
            fx = cambio_eur_usd()
        except Exception:
            fx = None

    def esegui(lista, funzione):
        risultati = []
        for t in lista:
            try:
                if t["valuta"] == "USD" and not fx:
                    raise ValueError("cambio euro-dollaro non disponibile")
                risultati.append(funzione(t, fx))
            except Exception as e:
                print(f"ERRORE su {t.get('nome')} ({t.get('ticker')}): {e}")
                risultati.append({"nome": t.get("nome", "?"), "ticker": t.get("ticker", "?"),
                                  "nota": t.get("nota", ""), "errore": str(e)})
        return risultati

    titoli = esegui(portafoglio, analizza)
    watchlist = esegui(watchlist_cfg, analizza_watch)
    etf_mensili = esegui(ETF_MENSILI, analizza_watch)

    posseduti = {t.get("ticker") for t in portafoglio}
    watchlist_ai = seleziona(
        AI_UNIVERSO, N_AI, "watchlist_ai",
        punteggio=lambda r: r["perf"].get("6m") if r["perf"].get("6m") is not None else -999.0,
        descrivi=lambda pos, tot, p: (f"{pos}\u00b0 su {tot} titoli AI per performance a 6 mesi ({p:+.1f}%)"
                                      if p > -999 else f"{pos}\u00b0 su {tot} titoli AI"),
        fx=fx)
    watchlist_div = seleziona(
        DIV_UNIVERSO, N_DIV, "watchlist_dividendi",
        punteggio=lambda r: r["rend_div"],
        descrivi=lambda pos, tot, p: f"{pos}\u00b0 su {tot} titoli per rendimento da dividendo ({p:.1f}% annuo)",
        fx=fx, ammesso=lambda r: DIV_MIN <= r["rend_div"] <= DIV_MAX, escludi=posseduti)

    ok = [x for x in titoli if "errore" not in x]
    if not ok:
        raise SystemExit("Nessun titolo aggiornato")

    valore = sum(x["valore"] for x in ok)
    carico = sum(x["carico"] for x in ok)
    dividendi = riepilogo_dividendi(ok)
    totale = {
        "valore": round(valore, 2),
        "carico": round(carico, 2),
        "guadagno": round(valore - carico, 2),
        "guadagno_pct": round((valore / carico - 1) * 100, 2) if carico else 0.0,
        "dividendo_annuo": dividendi["stimato_12m"],
        "n_compra": sum(1 for x in ok if x["verdetto"] == "COMPRA"),
        "n_tieni": sum(1 for x in ok if x["verdetto"] == "TIENI"),
        "n_vendi": sum(1 for x in ok if x["verdetto"] == "VENDI"),
        "n_errori": len(titoli) - len(ok),
    }

    out = {
        "aggiornato": datetime.now().strftime("%d/%m/%Y %H:%M"),
        # configurazione in uso: la pagina la usa per creare portafoglio.json la prima volta
        "config": {"obiettivo_mensile": obiettivo, "portafoglio": portafoglio, "watchlist": watchlist_cfg},
        "totale": totale,
        "dividendi": dividendi,
        "titoli": titoli,
        "watchlist": watchlist,
        "watchlist_ai": watchlist_ai,
        "watchlist_dividendi": watchlist_div,
        "etf_mensili": etf_mensili,
    }
    scrivi_json("dati.json", out)


if __name__ == "__main__":
    main()
