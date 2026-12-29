import altair as alt
import streamlit as st
import yfinance as yf


@st.cache_data(ttl=900, show_spinner="Chargement des prix...")
def load(symbol):
    data = yf.Ticker(symbol).history(period="730d", interval="1h").dropna()
    if data.empty:
        raise ValueError("aucune donnée pour ce symbole")
    return data


def make_zones(data):
    highs, lows = list(data["High"]), list(data["Low"])
    width = (data["High"] - data["Low"]).mean()
    points = []
    for i in range(5, len(highs) - 5):
        if highs[i] == max(highs[i-5:i+6]):
            points.append(highs[i])
        if lows[i] == min(lows[i-5:i+6]):
            points.append(lows[i])
    zones = []
    for p in sorted(points):
        if zones and p - zones[-1][0] <= width:
            zones[-1].append(p)
        else:
            zones.append([p])
    return zones, width


def describe(zone):
    if zone is None:
        return "aucune"
    return f"{zone[0]:.6g} - {zone[-1]:.6g} ({len(zone)} touches)"


def analyse(data):
    zones, _ = make_zones(data)
    price = data["Close"].iloc[-1]
    buy = max([z for z in zones if z[-1] < price], key=len, default=None)
    sell = max([z for z in zones if z[0] > price], key=len, default=None)
    st.metric("Prix", f"{price:.6g}")
    st.write(f"🟢 Zone d'achat : {describe(buy)}")
    st.write(f"🔴 Zone de vente : {describe(sell)}")

    table = data[["Close"]].copy()
    table["Date"] = data.index.tz_localize(None)
    y = alt.Y("Close:Q", title=None, scale=alt.Scale(zero=False))
    chart = alt.Chart(table).mark_line(color="#00D4FF", strokeWidth=1).encode(
        x=alt.X("Date:T", title=None), y=y)
    for zone, color in ((buy, "#16A34A"), (sell, "#DC2626")):
        if zone:
            band = alt.Chart(alt.Data(values=[{"a": float(zone[0]), "b": float(zone[-1])}]))
            chart += band.mark_rect(color=color, opacity=0.6).encode(y="a:Q", y2="b:Q")
    st.altair_chart(chart, use_container_width=True)


def backtest(data):
    cut = int(len(data) * 0.7)
    old, new = data.iloc[:cut], data.iloc[cut:]
    zones, width = make_zones(old)
    d = 3 * width
    highs, lows = list(new["High"]), list(new["Low"])
    closes = list(new["Close"])
    ma = data["Close"].rolling(500).mean()
    up = list((ma.shift(1) > ma.shift(101)).iloc[cut:])

    wins = losses = 0
    for z in [z for z in zones if len(z) >= 5]:
        trade = None
        for i in range(1, len(closes)):
            first = False
            if trade is None:
                if up[i] and closes[i-1] > z[-1] and lows[i] <= z[-1]:
                    trade = (1, z[-1] + d, z[-1] - d)
                elif not up[i] and closes[i-1] < z[0] and highs[i] >= z[0]:
                    trade = (-1, z[0] - d, z[0] + d)
                else:
                    continue
                first = True
            side, target, stop = trade
            lost = lows[i] <= stop if side == 1 else highs[i] >= stop
            won = highs[i] >= target if side == 1 else lows[i] <= target
            if lost:
                losses += 1
                trade = None
            elif won and not first:
                wins += 1
                trade = None

    total = wins + losses
    if total == 0:
        st.info("Aucun test possible sur ce marché.")
    else:
        st.write(f"{total} tests : {wins} rebonds, {losses} échecs")
        st.metric("Réussite", f"{100 * wins / total:.1f} %")


st.set_page_config(page_title="DEVON APP", page_icon="📈")
st.title("DEVON APP")
st.warning("Outil d'analyse : pas un signal d'achat ou de vente.")

symbol = st.text_input("Marché", "EURUSD=X").strip()
left, right = st.columns(2)
run = left.button("Analyser", type="primary", use_container_width=True)
test = right.button("Tester les zones", use_container_width=True)

if run or test:
    try:
        data = load(symbol)
        if run:
            analyse(data)
        else:
            backtest(data)
    except Exception as error:
        st.error(f"Erreur : {error}")
