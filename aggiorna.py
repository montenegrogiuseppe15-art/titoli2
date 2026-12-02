import yfinance as yf
import json
from datetime import datetime

TICKER = "MOND.MI"
QUANTITA = 40
PREZZO_CARICO = 2.135
DIVIDENDO_ANNUO = 0.154

dati = yf.Ticker(TICKER).history(period="1y")
chiusure = dati["Close"]
prezzo = float(chiusure.iloc[-1])
prec = float(chiusure.iloc[-2])

ma50 = float(chiusure.tail(50).mean())
ma200 = float(chiusure.tail(200).mean())

delta = chiusure.diff()
guadagni = delta.clip(lower=0).rolling(14).mean()
perdite = (-delta.clip(upper=0)).rolling(14).mean()
rsi = float(100 - 100 / (1 + guadagni.iloc[-1] / perdite.iloc[-1]))

rend_div = DIVIDENDO_ANNUO / prezzo * 100

punti = 0
motivi = []
if ma50 > ma200:
    punti += 1
    motivi.append("Trend positivo: media a 50 giorni sopra la 200")
else:
    punti -= 1
    motivi.append("Trend negativo: media a 50 giorni sotto la 200")
if rsi < 30:
    punti += 1
    motivi.append(f"RSI {rsi:.0f}: ipervenduto")
elif rsi > 70:
    punti -= 1
    motivi.append(f"RSI {rsi:.0f}: ipercomprato")
else:
    motivi.append(f"RSI {rsi:.0f}: neutro")
if rend_div > 7:
    punti += 1
    motivi.append(f"Rendimento da dividendo alto: {rend_div:.1f}%")
else:
    motivi.append(f"Rendimento da dividendo: {rend_div:.1f}%")

verdetto = "COMPRA" if punti >= 2 else "VENDI" if punti <= -2 else "TIENI"

out = {
    "aggiornato": datetime.now().strftime("%d/%m/%Y %H:%M"),
    "prezzo": round(prezzo, 3),
    "variazione": round((prezzo / prec - 1) * 100, 2),
    "valore": round(prezzo * QUANTITA, 2),
    "guadagno": round((prezzo - PREZZO_CARICO) * QUANTITA, 2),
    "guadagno_pct": round((prezzo / PREZZO_CARICO - 1) * 100, 2),
    "ma50": round(ma50, 3),
    "ma200": round(ma200, 3),
    "rsi": round(rsi, 1),
    "rend_div": round(rend_div, 2),
    "dividendo_anno": round(DIVIDENDO_ANNUO * QUANTITA, 2),
    "verdetto": verdetto,
    "motivi": motivi,
}
json.dump(out, open("dati.json", "w"), ensure_ascii=False)