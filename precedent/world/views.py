"""Cards and charts for a country page (same look and ranges as Economic Lens)."""
from __future__ import annotations

import time

import config
from ui.dashboard_data import Kpi, _arrow, _tone, _window, change_over
from world.catalog import BY_KEY, CountryData, stale

NA = "Not available on FRED"


def _freq_word(f: str) -> str:
    return (f or "").split(",")[0].lower() or "—"


def kpis(d: CountryData, rng: str) -> list[Kpi]:
    out = []
    for key in ("unemp", "growth", "infl", "short"):
        ind, info = BY_KEY[key], d.catalog.get(key, {})
        s = d.series.get(key)
        if s is None or s.empty:
            out.append(Kpi(key, ind["label"], "—", "", NA, "neutral", "flat", NA, ind["icon"]))
            continue
        delta, _, lab = change_over(s, rng)
        latest = s.index[-1]
        when = latest.strftime("%Y") if _freq_word(info.get("frequency")) == "annual" else latest.strftime("%b %Y")
        note = f"{delta:+.1f} pp {lab} · latest {when}"
        if stale(info):
            note = f"latest {when} · no newer data on FRED"
        units = info.get("units", "")
        cite = (f"[{info['series_id']}, percent change, computed from levels, as of {latest.date()}]"
                if info.get("transform") == "yoy" else f"[{info['series_id']}, {units}, as of {latest.date()}]")
        out.append(Kpi(key, ind["label"], f"{s.iloc[-1]:.1f}" if key != "short" else f"{s.iloc[-1]:.2f}", "%",
                       note, "neutral" if stale(info) else _tone(delta, ind["up_is"]), _arrow(delta), cite, ind["icon"]))
    # yield curve: 10-year minus short-term rate
    lng, sht = d.series.get("long"), d.series.get("short")
    if lng is not None and sht is not None and not lng.empty and not sht.empty:
        a = lng.resample("MS").mean()
        b = sht.resample("MS").mean()
        spread = (a - b).dropna()
        if not spread.empty:
            delta, _, lab = change_over(spread, rng)
            v = spread.iloc[-1]
            note = ("inverted · " if v < 0 else "") + f"{delta:+.2f} {lab} · latest {spread.index[-1]:%b %Y}"
            out.append(Kpi("spread", "10y minus short rate", f"{v:.2f}", "pp", note, "bad" if v < 0 else "neutral",
                           _arrow(delta), f"derived: {d.catalog['long']['series_id']} minus "
                           f"{d.catalog['short']['series_id']}, as of {spread.index[-1].date()}", "〰️"))
            return out
    out.append(Kpi("spread", "10y minus short rate", "—", "", NA, "neutral", "flat", NA, "〰️"))
    return out


def kpis_with_rings(d: CountryData, rng: str) -> list[Kpi]:
    from ui.dashboard_data import _fmt_level, ring_and_spark
    k = kpis(d, rng)
    for x in k:
        if x.key == "spread" and "long" in d.series and "short" in d.series:
            s = (d.series["long"].resample("MS").mean() - d.series["short"].resample("MS").mean()).dropna()
        else:
            s = d.series.get(x.key)
        if x.value != "—":
            r = ring_and_spark(s, rng)
            x.ring, x.spark, x.span = r["ring"], r["spark"], r["span"]
            x.lo, x.hi = _fmt_level(r["lo"], x.unit), _fmt_level(r["hi"], x.unit)
    return k


def charts(d: CountryData, rng: str) -> dict[str, str]:
    from agent.chart_style import REFERENCE, SERIES as COLORS, apply_style, label_line_ends
    apply_style()
    import matplotlib.pyplot as plt

    paths = {}
    stamp = f"{d.country.iso3}_{rng}_{int(time.time() * 1000) % 100000}"

    def save(fig, name):
        p = config.CHART_DIR / f"world_{name}_{stamp}.png"
        fig.tight_layout()
        fig.savefig(p, dpi=150, bbox_inches="tight")
        plt.close(fig)
        paths[name] = str(p)

    def line_panel(name, members, ylabel, zero=False):
        present = [(lab, d.series[k]) for k, lab in members if k in d.series and not d.series[k].empty]
        if not present:
            return
        fig, ax = plt.subplots(figsize=(5.2, 3.6))
        lines = []
        for i, (lab, s) in enumerate(present):
            w, _ = _window(s, rng)
            lines += ax.plot(w.index, w.values, color=COLORS[i % len(COLORS)], label=lab,
                             marker="o" if len(w) <= 12 else None, markersize=4)
        if zero:
            ax.axhline(0, color=REFERENCE, linewidth=0.8)
        ax.set_ylabel(ylabel)
        if len(lines) > 1:
            ax.legend(handles=lines, loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=len(lines))
        label_line_ends(ax)
        save(fig, name)

    line_panel("labor", [("unemp", "Unemployment")], "Percent")
    line_panel("inflation", [("infl", "Headline CPI"), ("core", "Core CPI")], "Percent change from year ago", zero=True)
    line_panel("rates", [("short", "Short-term rate"), ("long", "10-year yield")], "Percent")
    if "growth" in d.series and not d.series["growth"].empty:
        g, _ = _window(d.series["growth"], rng)
        fig, ax = plt.subplots(figsize=(5.2, 3.6))
        colors = [COLORS[0] if v >= 0 else COLORS[2] for v in g.values]
        width = 250 if len(g) < 40 else 60
        ax.bar(g.index, g.values, width=width, color=colors, edgecolor="#120f1f", linewidth=2)
        ax.axhline(0, color=REFERENCE, linewidth=0.8)
        ax.set_ylabel("Percent")
        save(fig, "growth")
    return paths


def sources(d: CountryData) -> list[dict]:
    rows = []
    for ind in [BY_KEY[k] for k in ("unemp", "growth", "infl", "core", "short", "long")]:
        info = d.catalog.get(ind["key"], {})
        s = d.series.get(ind["key"])
        rows.append({
            "Indicator": ind["label"],
            "FRED series": info.get("series_id") or "—",
            "Title": info.get("title") or NA,
            "Frequency": info.get("frequency") or "—",
            "Latest observation": (s.index[-1].date().isoformat() if s is not None and not s.empty else "—"),
            "Status": ("stale: no recent data" if stale(info) else "ok") if info.get("series_id") else NA,
            "Found by": info.get("how", "—"),
        })
    return rows


def latest_summary(d: CountryData) -> str:
    dates = [s.index[-1] for s in d.series.values() if s is not None and not s.empty]
    return max(dates).strftime("%d %b %Y") if dates else "—"

