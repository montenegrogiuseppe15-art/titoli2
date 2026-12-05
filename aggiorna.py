import json
import math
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
PORTAFOGLIO = [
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
    # Ordine prenotato per il 14/12/2026: 16 azioni (8 pagate 187,60 = 1500,80 euro + 8 regalate),
    # bloccate per tre anni. Carico totale = 1787,84 + 1500,80 = 3288,64 euro.
    {"nome": "EssilorLuxottica", "ticker": "EL.PA", "carico": 3288.64, "valuta": "EUR",
     "movimenti": [{"data": "2023-12-05", "quantita": 8},
                   {"data": "2025-04-16", "quantita": 8},
                   {"data": "2026-12-14", "quantita": 16, "costo": 1500.80}],
     "vincoli": [{"quantita": 8, "fino_al": "2028-04-17"},
                 {"quantita": 8, "fino_al": "2026-12-05"},
                 {"quantita": 16, "fino_al": "2029-12-14"}]},
]

# ----------------------------------------------------------------------------
# WATCHLIST: titoli da tenere d'occhio. Per aggiungerne uno basta una riga.
#   nota = perche' e' in lista
# ----------------------------------------------------------------------------
WATCHLIST = [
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
    settore = info.get("sector")
    return {
        "pe": round(pe, 1) if pe else None,
        "pe_atteso": round(pe_atteso, 1) if pe_atteso else None,
        "payout": round(payout * 100) if payout else None,
        "cap_mld": round(cap / cambio / 1e9, 1) if cap else None,
        "settore": SETTORI.get(settore, settore),
        "target": round(target / cambio, 2) if target else None,
        "upside": round((target / prezzo_loc - 1) * 100, 1) if target and prezzo_loc else None,
    }


def indicatori(tk, chiusure, cambio, div):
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
        "fondamentali": fondamentali(tk, cambio, prezzo_loc),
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


def analizza_watch(t, fx):
    tk = yf.Ticker(t["ticker"])
    chiusure = scarica_prezzi(tk)
    cambio = fx if t["valuta"] == "USD" else 1.0
    base = indicatori(tk, chiusure, cambio, leggi_dividendi(tk))
    base.update({"nome": t["nome"], "ticker": t["ticker"], "nota": t.get("nota", "")})
    return base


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
    fx = None
    if any(t["valuta"] == "USD" for t in PORTAFOGLIO + WATCHLIST):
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
                print(f"ERRORE su {t['nome']} ({t['ticker']}): {e}")
                risultati.append({"nome": t["nome"], "ticker": t["ticker"],
                                  "nota": t.get("nota", ""), "errore": str(e)})
        return risultati

    titoli = esegui(PORTAFOGLIO, analizza)
    watchlist = esegui(WATCHLIST, analizza_watch)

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
        "guadagno_pct": round((valore / carico - 1) * 100, 2),
        "dividendo_annuo": dividendi["stimato_12m"],
        "n_compra": sum(1 for x in ok if x["verdetto"] == "COMPRA"),
        "n_tieni": sum(1 for x in ok if x["verdetto"] == "TIENI"),
        "n_vendi": sum(1 for x in ok if x["verdetto"] == "VENDI"),
        "n_errori": len(titoli) - len(ok),
    }

    out = {
        "aggiornato": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "totale": totale,
        "dividendi": dividendi,
        "titoli": titoli,
        "watchlist": watchlist,
    }
    with open("dati.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
