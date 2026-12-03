import json
from datetime import datetime

import pandas as pd
import yfinance as yf

# Una voce per titolo:
#   nome       = come vuoi vederlo nella pagina
#   ticker     = codice su Yahoo Finance
#   carico     = valore di carico TOTALE delle azioni che possiedi oggi, in euro
#                (commissioni comprese)
#   valuta     = valuta in cui il titolo e' quotato (EUR o USD)
#   movimenti  = acquisti (quantita positiva) e vendite (quantita negativa) con la data
#   vincoli    = (facoltativo) azioni bloccate fino a una certa data, es. titoli PEE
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
    {"nome": "Intesa Sanpaolo", "ticker": "ISP.MI", "carico": 32.60, "valuta": "EUR",
     "movimenti": [{"data": "2026-03-18", "quantita": 5}]},
    {"nome": "Stellantis", "ticker": "STLAM.MI", "carico": 44.06, "valuta": "EUR",
     "movimenti": [{"data": "2026-02-10", "quantita": 5}]},
    # Titoli PEE: per ogni azione acquistata ne e' stata regalata una.
    # Carico = 4 x 282,05 + 4 x 164,91 = 1787,84 euro.
    {"nome": "EssilorLuxottica", "ticker": "EL.PA", "carico": 1787.84, "valuta": "EUR",
     "movimenti": [{"data": "2023-12-05", "quantita": 8},
                   {"data": "2025-04-16", "quantita": 8}],
     "vincoli": [{"quantita": 8, "fino_al": "2028-04-17"},
                 {"quantita": 8, "fino_al": "2026-12-05"}]},
]

SOGLIA_DIVIDENDO_ALTO = 6.0   # rendimento annuo in % considerato alto
ALIQUOTA_STIMATA = 0.26       # trattenuta stimata sui dividendi (solo per la stima del netto)


def data(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


def fmt(d):
    return d.strftime("%d/%m/%Y")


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


def analizza(t, fx):
    tk = yf.Ticker(t["ticker"])
    chiusure = tk.history(period="2y")["Close"].dropna()
    if len(chiusure) < 20:
        raise ValueError("dati di prezzo insufficienti")

    cambio = fx if t["valuta"] == "USD" else 1.0
    movimenti = sorted(
        [{"data": data(m["data"]), "quantita": m["quantita"]} for m in t["movimenti"]],
        key=lambda m: m["data"],
    )
    q = sum(m["quantita"] for m in movimenti)

    prezzo_loc = float(chiusure.iloc[-1])
    prec_loc = float(chiusure.iloc[-2])
    prezzo = prezzo_loc / cambio
    valore = prezzo * q
    guadagno = valore - t["carico"]

    # Dividendi: ultimi 12 mesi (per il rendimento) e storico (per quanto hai incassato)
    ttm_loc = 0.0
    ultimo_stacco = None
    ultimo_importo = None
    storici = []
    div = tk.dividends
    if div is not None and len(div) > 0:
        div = div.copy()
        div.index = pd.to_datetime(div.index).tz_localize(None)
        limite = pd.Timestamp.now() - pd.Timedelta(days=365)
        ttm_loc = float(div[div.index > limite].sum())
        ultimo_stacco = fmt(div.index[-1])
        ultimo_importo = float(div.iloc[-1]) / cambio
        for ex, importo in div.items():
            giorno = ex.date()
            azioni = sum(m["quantita"] for m in movimenti if m["data"] < giorno)
            if azioni > 0:
                per_azione = float(importo) / cambio
                storici.append({
                    "iso": giorno.isoformat(),
                    "data": fmt(giorno),
                    "azioni": azioni,
                    "per_azione": round(per_azione, 4),
                    "lordo": round(per_azione * azioni, 2),
                })
    rend_div = ttm_loc / prezzo_loc * 100 if prezzo_loc else 0.0
    dividendo_annuo = ttm_loc / cambio * q

    # Segnali
    ma50 = float(chiusure.tail(50).mean())
    rsi = rsi14(chiusure)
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

    # Azioni ancora bloccate (es. titoli PEE)
    oggi = datetime.now().date()
    vincoli = []
    for v in sorted(t.get("vincoli", []), key=lambda v: v["fino_al"]):
        scadenza = data(v["fino_al"])
        if scadenza > oggi:
            vincoli.append({"quantita": v["quantita"], "fino_al": fmt(scadenza)})

    return {
        "nome": t["nome"],
        "ticker": t["ticker"],
        "quantita": q,
        "movimenti": [{"data": fmt(m["data"]), "quantita": m["quantita"]} for m in movimenti],
        "prezzo": round(prezzo, 3),
        "variazione": round((prezzo_loc / prec_loc - 1) * 100, 2),
        "valore": round(valore, 2),
        "carico": round(t["carico"], 2),
        "guadagno": round(guadagno, 2),
        "guadagno_pct": round(guadagno / t["carico"] * 100, 2),
        "min52": round(float(chiusure.tail(252).min()) / cambio, 3),
        "max52": round(float(chiusure.tail(252).max()) / cambio, 3),
        "storico": {
            "date": [d.strftime("%Y-%m-%d") for d in chiusure.index[-130:]],
            "prezzi": [round(float(p) / cambio, 3) for p in chiusure.tail(130)],
        },
        "ma50": round(ma50 / cambio, 3),
        "ma200": round(ma200 / cambio, 3) if ma200 else None,
        "rsi": round(rsi, 1),
        "rend_div": round(rend_div, 2),
        "dividendo_annuo": round(dividendo_annuo, 2),
        "ultimo_stacco": ultimo_stacco,
        "ultimo_importo": round(ultimo_importo, 4) if ultimo_importo else None,
        "dividendi_storici": storici,
        "vincoli": vincoli,
        "verdetto": verdetto,
        "punti": punti,
        "motivi": motivi,
    }


def riepilogo_dividendi(ok):
    elenco = []
    per_anno = {}
    per_titolo = {}
    for x in ok:
        for d in x["dividendi_storici"]:
            elenco.append({**d, "nome": x["nome"]})
            anno = d["iso"][:4]
            per_anno[anno] = per_anno.get(anno, 0) + d["lordo"]
            per_titolo[x["nome"]] = per_titolo.get(x["nome"], 0) + d["lordo"]
    elenco.sort(key=lambda e: e["iso"], reverse=True)
    totale = sum(e["lordo"] for e in elenco)
    return {
        "lordo_totale": round(totale, 2),
        "netto_stimato": round(totale * (1 - ALIQUOTA_STIMATA), 2),
        "per_anno": {a: round(v, 2) for a, v in per_anno.items()},
        "per_titolo": {n: round(v, 2) for n, v in per_titolo.items()},
        "elenco": elenco,
    }


def main():
    fx = None
    if any(t["valuta"] == "USD" for t in PORTAFOGLIO):
        try:
            fx = cambio_eur_usd()
        except Exception:
            fx = None

    titoli = []
    for t in PORTAFOGLIO:
        try:
            if t["valuta"] == "USD" and not fx:
                raise ValueError("cambio euro-dollaro non disponibile")
            titoli.append(analizza(t, fx))
        except Exception as e:
            print(f"ERRORE su {t['nome']} ({t['ticker']}): {e}")
            titoli.append({"nome": t["nome"], "ticker": t["ticker"], "errore": str(e)})

    ok = [x for x in titoli if "errore" not in x]
    if not ok:
        raise SystemExit("Nessun titolo aggiornato")

    valore = sum(x["valore"] for x in ok)
    carico = sum(x["carico"] for x in ok)
    totale = {
        "valore": round(valore, 2),
        "carico": round(carico, 2),
        "guadagno": round(valore - carico, 2),
        "guadagno_pct": round((valore / carico - 1) * 100, 2),
        "dividendo_annuo": round(sum(x["dividendo_annuo"] for x in ok), 2),
        "n_compra": sum(1 for x in ok if x["verdetto"] == "COMPRA"),
        "n_tieni": sum(1 for x in ok if x["verdetto"] == "TIENI"),
        "n_vendi": sum(1 for x in ok if x["verdetto"] == "VENDI"),
        "n_errori": len(titoli) - len(ok),
    }

    out = {
        "aggiornato": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "totale": totale,
        "dividendi": riepilogo_dividendi(ok),
        "titoli": titoli,
    }
    with open("dati.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
