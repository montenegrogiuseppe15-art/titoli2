import json
from datetime import datetime

import pandas as pd
import yfinance as yf

# Una riga per titolo:
#   nome     = come vuoi vederlo nella pagina
#   ticker   = codice su Yahoo Finance
#   quantita = numero di azioni
#   carico   = valore di carico TOTALE in euro (commissioni comprese)
#   valuta   = valuta in cui il titolo e' quotato (EUR o USD)
PORTAFOGLIO = [
    {"nome": "Mondadori", "ticker": "MN.MI", "quantita": 40, "carico": 92.40, "valuta": "EUR"},
    {"nome": "Bending Spoons", "ticker": "BSP", "quantita": 10, "carico": 345.72, "valuta": "USD"},
    {"nome": "Realty Income", "ticker": "O", "quantita": 2, "carico": 116.13, "valuta": "USD"},
    {"nome": "Maire", "ticker": "MAIRE.MI", "quantita": 5, "carico": 55.50, "valuta": "EUR"},
    {"nome": "Terna", "ticker": "TRN.MI", "quantita": 5, "carico": 48.22, "valuta": "EUR"},
    {"nome": "Moncler", "ticker": "MONC.MI", "quantita": 1, "carico": 52.87, "valuta": "EUR"},
    {"nome": "Intesa Sanpaolo", "ticker": "ISP.MI", "quantita": 5, "carico": 32.60, "valuta": "EUR"},
    {"nome": "Stellantis", "ticker": "STLAM.MI", "quantita": 5, "carico": 44.06, "valuta": "EUR"},
]

SOGLIA_DIVIDENDO_ALTO = 6.0  # rendimento annuo in % considerato alto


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
    prezzo_loc = float(chiusure.iloc[-1])
    prec_loc = float(chiusure.iloc[-2])
    prezzo = prezzo_loc / cambio
    q = t["quantita"]
    valore = prezzo * q
    guadagno = valore - t["carico"]

    # Dividendi degli ultimi 12 mesi
    ttm_loc = 0.0
    ultimo_stacco = None
    ultimo_importo = None
    div = tk.dividends
    if div is not None and len(div) > 0:
        div = div.copy()
        div.index = pd.to_datetime(div.index).tz_localize(None)
        limite = pd.Timestamp.now() - pd.Timedelta(days=365)
        ttm_loc = float(div[div.index > limite].sum())
        ultimo_stacco = div.index[-1].strftime("%d/%m/%Y")
        ultimo_importo = float(div.iloc[-1]) / cambio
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

    return {
        "nome": t["nome"],
        "ticker": t["ticker"],
        "quantita": q,
        "prezzo": round(prezzo, 3),
        "variazione": round((prezzo_loc / prec_loc - 1) * 100, 2),
        "valore": round(valore, 2),
        "carico": round(t["carico"], 2),
        "guadagno": round(guadagno, 2),
        "guadagno_pct": round(guadagno / t["carico"] * 100, 2),
        "ma50": round(ma50 / cambio, 3),
        "ma200": round(ma200 / cambio, 3) if ma200 else None,
        "rsi": round(rsi, 1),
        "rend_div": round(rend_div, 2),
        "dividendo_annuo": round(dividendo_annuo, 2),
        "ultimo_stacco": ultimo_stacco,
        "ultimo_importo": round(ultimo_importo, 4) if ultimo_importo else None,
        "verdetto": verdetto,
        "punti": punti,
        "motivi": motivi,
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
        "titoli": titoli,
    }
    with open("dati.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
