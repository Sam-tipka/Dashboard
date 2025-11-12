
# %%
# %%
# %%
# %%
# --- Vibe Dashboard (v14) ---
# Moving (scrolling) background + Personalized greeting + Time zones + Market tiles
# + Stocks + System stats + Recent Scores + Shareable URL (?name=, ?greet=, ?brk=)
# Run: streamlit run vibe_dashboard_v14.py

import time, random, string
from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import pandas as pd
import plotly.express as px
import psutil
import requests
import streamlit as st
import yfinance as yf

# ---- Time zones ----
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None  # fallback: server tz

# -----------------------
# Page & query params
# -----------------------
st.set_page_config(page_title="Vibe Dashboard", layout="wide")
params = st.query_params

# ---- Robust query-param accessors (handle list, string, empty) ----
def qp_raw(key, default):
    v = params.get(key, None)
    if v is None:
        return default
    if isinstance(v, list):
        if not v or v[0] == "":
            return default
        return v[0]
    return default if v == "" else v

def qp_str(key, default):
    return str(qp_raw(key, default))

def qp_bool(key, default):
    v = str(qp_raw(key, int(default))).strip()
    if v.lower() in ("true", "t", "yes", "y"): return True
    if v.lower() in ("false", "f", "no", "n"): return False
    try: return bool(int(v))
    except: return default

def _parse_hex(s: str, default="005643"):
    s = (s or "").strip().lstrip("#")
    good = set(string.hexdigits)
    if len(s) in (3, 6) and all(c in good for c in s):
        return "#" + s.upper()
    return "#" + default

# Read params safely
theme      = qp_str("theme", "Emerald/Gold")
accent     = _parse_hex(qp_str("accent", "005643"))
show_sys   = qp_bool("show_sys", True)
name_qp    = qp_str("name", "")
brk_class  = qp_str("brk", "B")      # "A" or "B"
greet_pref = qp_str("greet", "auto") # "auto", "Welcome", "Hello"

def choose_greeting(gpref: str) -> str:
    if gpref.lower() in ("welcome", "hello"):
        return gpref.capitalize()
    return random.choice(["Welcome", "Hello"])

# -----------------------
# Sidebar
# -----------------------
with st.sidebar:
    st.title("⚙️ Controls")
    theme = st.selectbox(
        "Palette",
        ["Emerald/Gold", "Ocean", "Sunset", "Mono", "Random"],
        index=["Emerald/Gold","Ocean","Sunset","Mono","Random"].index(theme)
        if theme in ["Emerald/Gold","Ocean","Sunset","Mono","Random"] else 0,
        key="k_theme"
    )
    accent = st.color_picker("Accent", value=accent, key="k_accent")
    name_qp = st.text_input("Greeting name (optional)", value=name_qp, key="k_name")
    greet_pref = st.selectbox(
        "Greeting style", ["auto", "Welcome", "Hello"],
        index=["auto","Welcome","Hello"].index(greet_pref) if greet_pref in {"auto","Welcome","Hello"} else 0,
        key="k_greet"
    )
    brk_class = st.selectbox("Berkshire class", ["B","A"], index=0 if brk_class!="A" else 1, key="k_brk")
    show_sys = st.toggle("Show system stats", value=show_sys, key="k_sys")

# -----------------------
# Background (moves with scroll) + palette
# -----------------------
def get_palette(name: str):
    if name == "Emerald/Gold": return ["#0F172A", "#005643", "#EDE6D6", accent]
    if name == "Ocean":        return ["#0B233F", "#1B98E0", "#E8F1F2", accent]
    if name == "Sunset":       return ["#1F1B24", "#F59E0B", "#FDE68A", accent]
    if name == "Mono":         return ["#0F172A", "#334155", "#CBD5E1", accent]
    seed = int(datetime.now().timestamp()) // 3600
    rng = np.random.default_rng(seed)
    return ["#" + "".join(rng.choice(list("0123456789ABCDEF"), 6)) for _ in range(3)] + [accent]

PALETTE = get_palette(theme)

st.markdown(
    f"""
    <style>
      .stApp {{
        /* Background follows scroll (not fixed) */
        background:
          radial-gradient(1000px 400px at 80% 0%, {PALETTE[3]}22 0%, transparent 60%),
          linear-gradient(180deg, #0B1220 0%, #0F172A 40%, #0B1220 100%),
          repeating-linear-gradient(0deg, transparent 0px, transparent 39px, #ffffff0f 40px),
          repeating-linear-gradient(90deg, transparent 0px, transparent 39px, #ffffff0f 40px);
        background-attachment: scroll, scroll, scroll, scroll; /* key change */
        background-size: cover, cover, auto, auto;
        background-position: center top, center top, left top, left top;
      }}
      .block-container {{ max-width: 1200px; padding-top: 1.2rem; padding-bottom: 3rem; }}
      .card {{
        padding: 14px 16px; border-radius: 14px; background: rgba(255,255,255,0.92);
        border: 1px solid #e9e9e9;
      }}
      .metric-big {{ font-size: 28px; font-weight: 700; margin: 0; }}
      .metric-sub {{ font-size: 13px; opacity: .75; margin: 0; }}
      .score-card {{
        padding: 10px 12px; border-radius: 12px; background: rgba(255,255,255,0.95);
        border: 1px solid #eaeaea; margin-bottom: 8px;
      }}
    </style>
    """,
    unsafe_allow_html=True,
)

# -----------------------
# Shareable link (includes greet)
# -----------------------
state_for_url = {
    "theme": theme,
    "accent": accent.lstrip("#"),
    "show_sys": int(show_sys),
    "name": name_qp,
    "brk": brk_class,
    "greet": greet_pref,
}
st.query_params.update(state_for_url)
try:
    ctx = st.runtime.scriptrunner.get_script_run_ctx()
    base_url = getattr(ctx, "request_url", "http://localhost:8501")
except Exception:
    base_url = "http://localhost:8501"
share_link = f"{base_url}?{urlencode(state_for_url)}"
st.sidebar.markdown(f"🔗 **[Sharable link]({share_link})**")

# -----------------------
# Header (personalized greeting)
# -----------------------
greet_word = choose_greeting(greet_pref)
display_name = name_qp.strip()

if display_name:
    headline = f"{greet_word}, {display_name}"
    sub = "Time zones & markets at a glance."
else:
    headline = f"{greet_word} there"
    sub = "Time zones & markets at a glance."

st.markdown(
    f"""
    <div class="card" style="background: linear-gradient(135deg, #ffffff10, #ffffff05); border: 1px solid #ffffff20; color: #fff;">
      <h1 style="margin:0;">{headline}</h1>
      <p style="margin:.25rem 0 0; opacity:.9;">{sub}</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("")

# -----------------------
# Time Zone Row
# -----------------------
def local_now(tz_name: str):
    if ZoneInfo is None:
        return datetime.now(), "(server tz)"
    tz = ZoneInfo(tz_name)
    return datetime.now(tz), tz.key

TZS = [
    ("San Francisco", "America/Los_Angeles", "PT"),
    ("Fargo",         "America/Chicago",     "CT"),
    ("Austin",        "America/Chicago",     "CT"),
    ("New York City", "America/New_York",    "ET"),
]

tcols = st.columns(4)
for col, (city, tzname, label) in zip(tcols, TZS):
    now, _ = local_now(tzname)
    with col:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        time_str = now.strftime('%I:%M %p').lstrip('0')
        date_str = now.strftime('%a, %b %d').replace(' 0', ' ')
        st.markdown(f"<p class='metric-sub'>{city} ({label})</p>", unsafe_allow_html=True)
        st.markdown(f"<p class='metric-big'>{time_str}</p>", unsafe_allow_html=True)
        st.markdown(f"<p class='metric-sub'>{date_str}</p>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

# -----------------------
# Market Tiles (DJI, S&P, BRK)
# -----------------------
@st.cache_data(ttl=30, show_spinner=False)
def last_price_and_change(ticker: str):
    for period, interval in [("1d","1m"), ("5d","1d")]:
        try:
            df = yf.download(tickers=ticker, period=period, interval=interval,
                             auto_adjust=True, progress=False, threads=True)
            if not df.empty:
                close = float(df["Close"].iloc[-1])
                prev = float(df["Close"].iloc[-2]) if len(df) > 1 else close
                return close, (close - prev) / prev * 100.0
        except Exception:
            pass
    return None, None

def tile(label: str, ticker: str, col):
    price, pct = last_price_and_change(ticker)
    with col:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown(f"<p class='metric-sub'>{label} <span style='opacity:.7;'>({ticker})</span></p>", unsafe_allow_html=True)
        if price is None:
            st.markdown("<p class='metric-big'>—</p><p class='metric-sub'>no data</p>", unsafe_allow_html=True)
        else:
            arrow = "▲" if (pct or 0) >= 0 else "▼"
            st.markdown(f"<p class='metric-big'>${price:,.2f}</p>", unsafe_allow_html=True)
            st.markdown(f"<p class='metric-sub'>{arrow} {pct:+.2f}% today</p>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

mcols = st.columns(3)
tile("Dow Jones", "^DJI", mcols[0])
tile("S&P 500", "^GSPC", mcols[1])
tile(f"Berkshire Hathaway {brk_class}", "BRK-B" if brk_class=="B" else "BRK-A", mcols[2])

st.divider()

# -----------------------
# Stocks line chart
# -----------------------
st.subheader("📈 Stocks (Portfolio Peek)")
with st.expander("Show stocks", expanded=True):
    s1, s2, s3 = st.columns([2,1,1])
    with s1:
        tickers_input = st.text_input("Tickers (comma or space separated)",
                                      value="NFLX FSLR META", key="k_tickers")
    with s2:
        period = st.selectbox("Lookback", ["1d","5d","1mo","3mo","6mo","1y","2y"], index=2, key="k_period")
    with s3:
        interval = st.selectbox("Interval", ["1m","5m","15m","30m","60m","1d"], index=5, key="k_interval")

    @st.cache_data(ttl=60, show_spinner=False)
    def fetch_prices(tickers_list, period_sel, interval_sel):
        return yf.download(
            tickers=tickers_list,
            period=period_sel,
            interval=interval_sel,
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )

    tickers = [t.strip().upper() for t in tickers_input.replace(",", " ").split() if t.strip()]
    if tickers:
        try:
            data = fetch_prices(tickers, period, interval)
            frames = []
            for t in tickers:
                df_t = data if len(tickers) == 1 else data.get(t, pd.DataFrame())
                if df_t is None or df_t.empty:
                    continue
                df_t = df_t.reset_index().rename(columns={"Date": "datetime"})
                df_t["ticker"] = t
                frames.append(df_t[["datetime","Close","ticker"]])
            if frames:
                tidy = pd.concat(frames, ignore_index=True)
                fig = px.line(
                    tidy, x="datetime", y="Close", color="ticker",
                    title=f"Prices ({period}, {interval})"
                )
                fig.update_layout(
                    template="plotly_white",
                    margin=dict(l=10, r=10, t=40, b=10),
                    paper_bgcolor="rgba(0,0,0,0)"
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.warning("No data returned—try a longer period or coarser interval.")
        except Exception as e:
            st.error(f"Could not fetch prices: {e}")
    else:
        st.info("Enter at least one ticker.")

st.divider()

# -----------------------
# System Stats
# -----------------------
if show_sys:
    st.subheader("🖥️ System Stats")
    try:
        import platform
        host = platform.node()
        st.caption(f"Source: {host} (stats from the machine running this app)")
        c1m, c2m, c3m = st.columns(3)
        with c1m:
            cpu = psutil.cpu_percent(interval=0.2)
            st.progress(min(int(cpu), 100), text=f"CPU % ({cpu:.0f}%)")
        with c2m:
            vm = psutil.virtual_memory()
            st.progress(min(int(vm.percent), 100), text=f"Memory % ({vm.percent:.0f}%)")
        with c3m:
            disk = psutil.disk_usage("/")
            st.progress(min(int(disk.percent), 100), text=f"Disk % ({disk.percent:.0f}%)")
    except Exception as e:
        st.info(f"System stats unavailable: {e}")

# -----------------------
# Recent Scores (NFL / NBA / MLB / NHL)
# -----------------------
@st.cache_data(ttl=120, show_spinner=False)
def fetch_espn_scoreboard(league: str):
    sport = {"nfl": "football", "nba": "basketball", "mlb": "baseball", "nhl": "hockey"}[league]
    url = f"https://site.api.espn.com/apis/v2/sports/{sport}/{league}/scoreboard"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {}

def parse_events(sb_json):
    out = []
    for ev in sb_json.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        teams = comp.get("competitors", [])
        status = comp.get("status", {}).get("type", {})
        detail = status.get("shortDetail") or status.get("description") or ""
        if len(teams) == 2:
            a = teams[0]; b = teams[1]
            out.append({
                "team1": a.get("team", {}).get("shortDisplayName") or a.get("team", {}).get("abbreviation") or a.get("team", {}).get("displayName",""),
                "score1": a.get("score",""),
                "team2": b.get("team", {}).get("shortDisplayName") or b.get("team", {}).get("abbreviation") or b.get("team", {}).get("displayName",""),
                "score2": b.get("score",""),
                "status": detail,
            })
    return out

st.subheader("🏟️ Recent Scores")
leagues = ["nfl", "nba", "mlb", "nhl"]
scores = []
for lg in leagues:
    sb = fetch_espn_scoreboard(lg)
    scores.extend(parse_events(sb))

scores = scores[:6] if len(scores) >= 4 else scores

if not scores:
    st.info("No live or recent games available right now.")
else:
    cols = st.columns(3)
    for i, game in enumerate(scores):
        col = cols[i % 3]
        with col:
            st.markdown(
                f"""
                <div class="score-card">
                  <div style="font-weight:600;">{game['team1']} {game['score1']} — {game['team2']} {game['score2']}</div>
                  <div style="font-size:12px; opacity:.75;">{game['status']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# -----------------------
# Version-agnostic auto-refresh (~60s)
# -----------------------
if "last_refresh" not in st.session_state:
    st.session_state["last_refresh"] = time.time()

if time.time() - st.session_state["last_refresh"] > 60:
    st.session_state["last_refresh"] = time.time()
    try:
        st.rerun()  # Streamlit ≥1.35
    except AttributeError:
        try:
            st.experimental_rerun()  # older versions
        except AttributeError:
            pass

# %%
