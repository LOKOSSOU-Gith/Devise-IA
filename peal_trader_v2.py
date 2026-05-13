#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PEAL TRADER v2 - EUR/USD [Pocket Option + Twelve Data]
Système multi-agents IA avec validation 2/3 pour options binaires

Auteur: Elisé
Version: 2.0 - EMA vraie + filtre ATR + vote 2/3
"""

import asyncio
import aiohttp
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
import re

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
TWELVE_DATA_API_KEY = "4222eb37333c48af85ef0c0b5b0266aa"
SYMBOL = "EUR/USD"

# Discord webhook
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1434845047949365250/g1W-q4n5c0w7lX5gdBHZlUz2UXm4lT0b2_MKyR1thZoj2bei2yCJphJY-Qf9P4RvJyoU"

# API Keys pour les agents IA (OpenRouter, Groq, Google)
OPENROUTER_API_KEY = ""  # À configurer pour DeepSeek R1
GROQ_API_KEY = ""        # À configurer pour Qwen3-32B
GEMINI_API_KEY = ""      # À configurer pour Gemma4-31B

# Seuil ATR minimum (3 pips pour EUR/USD)
ATR_MIN_PIPS = 0.00030

# Score minimum pour trader
MIN_SIGNAL_SCORE = 8


# ─────────────────────────────────────────────────────────────────────────────
# CLASSES DE DONNÉES
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Candle:
    datetime: str
    open: float
    high: float
    low: float
    close: float


@dataclass
class RSIValue:
    datetime: str
    rsi: float


@dataclass
class MACDValue:
    datetime: str
    macd: float
    signal: float
    histogram: float


@dataclass
class PocketOptionContext:
    offset_note: str = field(default_factory=lambda: "Les bougies Pocket Option sont OTC. Un écart de ±1-3 pips existe vs marché interbancaire Twelve Data.")
    alignement_m5_m1: str = ""
    tendance_m5: str = ""
    signal_entree_m1: str = ""
    expiry_recommande: str = ""
    action_recommandee: str = ""
    confidence_bonus: str = ""
    filtre_signal: str = ""
    raison_filtre: str = ""
    signal_force: int = 0
    signal_force_label: str = ""
    score_confiance_global: str = ""
    atr_analyse: Dict = field(default_factory=dict)


@dataclass
class M5Data:
    prix_actuel: Dict = field(default_factory=dict)
    indicateurs: Dict = field(default_factory=dict)
    niveaux_sr: Dict = field(default_factory=dict)
    pattern_m5: str = ""
    dernieres_bougies: List[Candle] = field(default_factory=list)


@dataclass
class M1Data:
    prix_actuel: Dict = field(default_factory=dict)
    indicateurs: Dict = field(default_factory=dict)
    pattern_m1: str = ""
    dernieres_bougies: List[Candle] = field(default_factory=list)


@dataclass
class ConsensusIA:
    votes: Dict = field(default_factory=lambda: {"CALL": 0, "PUT": 0, "ATTENDRE": 0})
    verdict: str = ""
    valide: bool = False
    raison: str = ""
    modeles_consultes: List[str] = field(default_factory=list)
    detail_votes: List[Dict] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# TWELVE DATA API
# ─────────────────────────────────────────────────────────────────────────────
class TwelveDataAPI:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.twelvedata.com"

    async def fetch_time_series(self, symbol: str, interval: str, outputsize: int = 200) -> Dict:
        """Récupère les données OHLCV"""
        url = f"{self.base_url}/time_series"
        params = {
            "symbol": symbol,
            "interval": interval,
            "outputsize": outputsize,
            "apikey": self.api_key
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                return await response.json()

    async def fetch_rsi(self, symbol: str, interval: str, time_period: int = 14, outputsize: int = 5) -> Dict:
        """Récupère le RSI"""
        url = f"{self.base_url}/rsi"
        params = {
            "symbol": symbol,
            "interval": interval,
            "time_period": time_period,
            "outputsize": outputsize,
            "apikey": self.api_key
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                return await response.json()

    async def fetch_macd(self, symbol: str, interval: str, fast_period: int = 12,
                         slow_period: int = 26, signal_period: int = 9, outputsize: int = 5) -> Dict:
        """Récupère le MACD"""
        url = f"{self.base_url}/macd"
        params = {
            "symbol": symbol,
            "interval": interval,
            "fast_period": fast_period,
            "slow_period": slow_period,
            "signal_period": signal_period,
            "outputsize": outputsize,
            "apikey": self.api_key
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as response:
                return await response.json()


# ─────────────────────────────────────────────────────────────────────────────
# CALCUL DES INDICATEURS
# ─────────────────────────────────────────────────────────────────────────────
class IndicatorCalculator:

    @staticmethod
    def parse_candles(values: List[Dict], limit: int = 25) -> List[Candle]:
        """Parse les bougies depuis les données Twelve Data"""
        return [
            Candle(
                datetime=c["datetime"],
                open=float(c["open"]),
                high=float(c["high"]),
                low=float(c["low"]),
                close=float(c["close"])
            )
            for c in (values or [])[:limit]
        ]

    @staticmethod
    def parse_rsi(values: List[Dict], limit: int = 5) -> List[RSIValue]:
        """Parse les valeurs RSI"""
        return [
            RSIValue(datetime=r["datetime"], rsi=float(r["rsi"]))
            for r in (values or [])[:limit]
        ]

    @staticmethod
    def parse_macd(values: List[Dict], limit: int = 5) -> List[MACDValue]:
        """Parse les valeurs MACD"""
        return [
            MACDValue(
                datetime=m["datetime"],
                macd=float(m["macd"]),
                signal=float(m["macd_signal"]),
                histogram=float(m["macd_hist"])
            )
            for m in (values or [])[:limit]
        ]

    @staticmethod
    def calc_sma(closes: List[float], period: int) -> float:
        """Calcule la Simple Moving Average"""
        if not closes or len(closes) == 0:
            return 0.0
        return sum(closes[:period]) / min(period, len(closes))

    @staticmethod
    def calc_ema(closes: List[float], period: int) -> float:
        """Calcule l'Exponential Moving Average (pondération exponentielle)"""
        if not closes or len(closes) == 0:
            return 0.0
        k = 2 / (period + 1)
        # Twelve Data = newest first → on reverse pour calculer chronologiquement
        ordered = list(reversed(closes))
        ema = ordered[0]
        for i in range(1, len(ordered)):
            ema = ordered[i] * k + ema * (1 - k)
        return ema

    @staticmethod
    def calc_atr(candles: List[Candle], period: int = 14) -> float:
        """Calcule l'Average True Range"""
        if not candles:
            return 0.0

        tr_values = []
        for i, c in enumerate(candles[:period]):
            if i == len(candles) - 1:
                tr_values.append(c.high - c.low)
            else:
                pc = candles[i + 1]
                tr = max(
                    c.high - c.low,
                    abs(c.high - pc.close),
                    abs(c.low - pc.close)
                )
                tr_values.append(tr)

        return sum(tr_values) / len(tr_values) if tr_values else 0.0

    @staticmethod
    def detect_pattern(c0: Optional[Candle], c1: Optional[Candle]) -> str:
        """Détecte le pattern de bougie"""
        if not c0 or not c1:
            return "Données insuffisantes"

        body0 = abs(c0.close - c0.open)
        range0 = c0.high - c0.low
        body1 = abs(c1.close - c1.open)

        if body0 < range0 * 0.1:
            return "Doji (indecision)"
        if c0.close > c0.open and c1.close < c1.open and body0 > body1:
            return "Bullish Engulfing"
        if c0.close < c0.open and c1.close > c1.open and body0 > body1:
            return "Bearish Engulfing"
        if c0.close > c0.open:
            return "Bougie haussiere"
        return "Bougie baissiere"

    @staticmethod
    def get_rsi_signal(rsi: float, tf: str) -> str:
        """Retourne le signal RSI"""
        if rsi > 70:
            return f"Surachat {tf} (>70)"
        if rsi > 60:
            return f"Zone haussiere {tf} (60-70)"
        if rsi < 30:
            return f"Survente {tf} (<30)"
        if rsi < 40:
            return f"Zone baissiere {tf} (30-40)"
        return f"Zone neutre {tf} (40-60)"


# ─────────────────────────────────────────────────────────────────────────────
# MOTEUR DE TRADING
# ─────────────────────────────────────────────────────────────────────────────
class PealTraderV2:
    def __init__(self):
        self.twelve_data = TwelveDataAPI(TWELVE_DATA_API_KEY)
        self.calculator = IndicatorCalculator()

    async def fetch_all_data(self) -> Dict:
        """Récupère toutes les données nécessaires"""
        async with aiohttp.ClientSession() as session:
            # M5 Data
            m5_ohlcv = await self.twelve_data.fetch_time_series(SYMBOL, "5min", 200)
            m5_rsi = await self.twelve_data.fetch_rsi(SYMBOL, "5min", 14, 5)
            m5_macd = await self.twelve_data.fetch_macd(SYMBOL, "5min", 12, 26, 9, 5)

            # M1 Data
            m1_ohlcv = await self.twelve_data.fetch_time_series(SYMBOL, "1min", 30)
            m1_rsi = await self.twelve_data.fetch_rsi(SYMBOL, "1min", 7, 5)

            return {
                "m5_ohlcv": m5_ohlcv,
                "m5_rsi": m5_rsi,
                "m5_macd": m5_macd,
                "m1_ohlcv": m1_ohlcv,
                "m1_rsi": m1_rsi
            }

    def calculate_indicators(self, data: Dict) -> Dict:
        """Calcule tous les indicateurs"""
        # Parse M5
        m5_candles = self.calculator.parse_candles(
            (data["m5_ohlcv"].get("values") or [])[:25], 25
        )
        m5_rsi = self.calculator.parse_rsi(
            (data["m5_rsi"].get("values") or [])[:5], 5
        )
        m5_macd = self.calculator.parse_macd(
            (data["m5_macd"].get("values") or [])[:5], 5
        )

        # Parse M1
        m1_candles = self.calculator.parse_candles(
            (data["m1_ohlcv"].get("values") or [])[:15], 15
        )
        m1_rsi = self.calculator.parse_rsi(
            (data["m1_rsi"].get("values") or [])[:5], 5
        )

        # Latest values
        latest_m5 = m5_candles[0] if m5_candles else None
        prev_m5 = m5_candles[1] if len(m5_candles) > 1 else None
        latest_m1 = m1_candles[0] if m1_candles else None
        latest_macd = m5_macd[0] if m5_macd else None
        prev_macd = m5_macd[1] if len(m5_macd) > 1 else None

        # Price variation
        price_diff = (latest_m5.close - prev_m5.close) if latest_m5 and prev_m5 else 0
        price_pct = ((price_diff / prev_m5.close) * 100) if prev_m5 and prev_m5.close else 0

        # RSI values
        latest_m5_rsi = m5_rsi[0].rsi if m5_rsi else 0
        latest_m1_rsi = m1_rsi[0].rsi if m1_rsi else 0

        # MACD histogram growing
        hist_growing = (
            latest_macd and prev_macd and
            latest_macd.histogram > prev_macd.histogram
        ) if latest_macd and prev_macd else False

        # Moving averages M5 (SMA)
        m5_closes = [c.close for c in m5_candles]
        ma5 = round(self.calculator.calc_sma(m5_closes, 5), 5)
        ma10 = round(self.calculator.calc_sma(m5_closes, 10), 5)
        ma20 = round(self.calculator.calc_sma(m5_closes, 20), 5)

        # EMA M1 (vraie EMA)
        m1_closes = [c.close for c in m1_candles]
        ema5_m1 = round(self.calculator.calc_ema(m1_closes, 5), 5)
        ema10_m1 = round(self.calculator.calc_ema(m1_closes, 10), 5)

        # ATR M5
        atr = round(self.calculator.calc_atr(m5_candles, 14), 5)

        # Support/Resistance levels (sur les mèches M5)
        m5_highs = [c.high for c in m5_candles[1:10]]
        m5_lows = [c.low for c in m5_candles[1:10]]

        closest_resistance = min(m5_highs, key=lambda h: abs(h - latest_m5.close)) if m5_highs else 0
        closest_support = min(m5_lows, key=lambda l: abs(l - latest_m5.close)) if m5_lows else 0

        near_resistance = any(abs(h - latest_m5.close) < atr * 0.5 for h in m5_highs) if m5_highs else False
        near_support = any(abs(l - latest_m5.close) < atr * 0.5 for l in m5_lows) if m5_lows else False

        # Trend direction
        m5_trend_up = ma5 > ma20
        m5_trend_dir = "HAUSSIER" if m5_trend_up else "BAISSIER"

        # M1 entry
        m1_above_ema = latest_m1.close > ema5_m1 if latest_m1 else False
        m1_up = m1_above_ema and latest_m1_rsi > 50
        m1_ent_dir = "HAUSSIER" if m1_up else "BAISSIER"

        # Alignment
        aligned = m5_trend_dir == m1_ent_dir
        alignment_status = "✅ ALIGNÉ — Signal validé" if aligned else "⚠️ CONFLICTUEL — Signal à éviter"

        # Expiry recommendation
        if not aligned:
            expiry_reco = "ATTENDRE ⏳ — M5 et M1 en conflit"
        else:
            expiry_reco = "5 minutes (volatilite elevee)" if atr > 0.0005 else "1 minute (scalping precis)"

        # Action recommendation
        action_recommandee = "ATTENDRE" if not aligned else ("CALL 📈" if m5_trend_up else "PUT 📉")

        # Pattern detection
        pattern_m5 = self.calculator.detect_pattern(
            m5_candles[0] if m5_candles else None,
            m5_candles[1] if len(m5_candles) > 1 else None
        )
        pattern_m1 = self.calculator.detect_pattern(
            m1_candles[0] if m1_candles else None,
            m1_candles[1] if len(m1_candles) > 1 else None
        )

        # MACD interpretation
        macd_signal = "🟡 Neutre"
        if latest_macd and latest_macd.macd > latest_macd.signal and latest_macd.histogram > 0:
            macd_signal = "🟢 Signal haussier"
        elif latest_macd and latest_macd.macd < latest_macd.signal and latest_macd.histogram < 0:
            macd_signal = "🔴 Signal baissier"
        else:
            macd_signal = "🟡 Croisement en cours"

        # Obstacle alert
        alerte_obstacle = (near_resistance and m5_trend_up) or (near_support and not m5_trend_up)

        return {
            "symbol": SYMBOL,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "pocketOptionContext": {
                "offsetNote": "Les bougies Pocket Option sont OTC. Un écart de ±1-3 pips existe vs marché interbancaire Twelve Data.",
                "alignementM5_M1": alignment_status,
                "tendanceM5": m5_trend_dir,
                "signalEntreeM1": m1_ent_dir,
                "expiryRecommande": expiry_reco,
                "actionRecommandee": action_recommandee,
                "confidenceBonus": "+15% (double confirmation M5+M1)" if aligned else "-25% (conflit timeframes)"
            },
            "m5Data": {
                "prixActuel": {
                    "open": latest_m5.open if latest_m5 else None,
                    "high": latest_m5.high if latest_m5 else None,
                    "low": latest_m5.low if latest_m5 else None,
                    "close": latest_m5.close if latest_m5 else None,
                    "datetime": latest_m5.datetime if latest_m5 else None,
                    "variation": f"{'+' if price_diff >= 0 else ''}{price_diff:.5f} ({price_pct:.4f}%)"
                },
                "indicateurs": {
                    "RSI14": {
                        "valeur": f"{latest_m5_rsi:.2f}",
                        "signal": self.calculator.get_rsi_signal(latest_m5_rsi, "M5"),
                        "historique": [{"datetime": r.datetime, "rsi": r.rsi} for r in m5_rsi]
                    },
                    "MACD": {
                        "macd": f"{latest_macd.macd:.5f}" if latest_macd else None,
                        "signal": f"{latest_macd.signal:.5f}" if latest_macd else None,
                        "histogram": f"{latest_macd.histogram:.5f}" if latest_macd else None,
                        "histGrowing": hist_growing,
                        "interpretation": macd_signal,
                        "historique": [
                            {"datetime": m.datetime, "macd": m.macd, "signal": m.signal, "histogram": m.histogram}
                            for m in m5_macd
                        ]
                    },
                    "MoyennesMobiles": {
                        "MA5": ma5,
                        "MA10": ma10,
                        "MA20": ma20,
                        "tendance": "📈 Haussière (MA5 > MA20)" if m5_trend_up else "📉 Baissière (MA5 < MA20)"
                    },
                    "ATR14": atr,
                    "volatilite": "Élevée" if atr > 0.0005 else "Faible"
                },
                "niveauxSR": {
                    "resistanceLaPlusProche": f"{closest_resistance:.5f}",
                    "supportLePlusProche": f"{closest_support:.5f}",
                    "prixProcheResistance": near_resistance,
                    "prixProcheSupport": near_support,
                    "alerteObstacle": "⚠️ Prix proche d'un obstacle M5 — prudence" if alerte_obstacle else "✅ Chemin libre"
                },
                "patternM5": pattern_m5,
                "dernieresBougies": [
                    {"datetime": c.datetime, "open": c.open, "high": c.high, "low": c.low, "close": c.close}
                    for c in m5_candles[:10]
                ]
            },
            "m1Data": {
                "prixActuel": {
                    "open": latest_m1.open if latest_m1 else None,
                    "high": latest_m1.high if latest_m1 else None,
                    "low": latest_m1.low if latest_m1 else None,
                    "close": latest_m1.close if latest_m1 else None,
                    "datetime": latest_m1.datetime if latest_m1 else None
                },
                "indicateurs": {
                    "RSI7": {
                        "valeur": f"{latest_m1_rsi:.2f}",
                        "signal": self.calculator.get_rsi_signal(latest_m1_rsi, "M1"),
                        "historique": [{"datetime": r.datetime, "rsi": r.rsi} for r in m1_rsi]
                    },
                    "EMA5_M1": ema5_m1,
                    "EMA10_M1": ema10_m1,
                    "emaMethod": "EMA vraie (pondération exponentielle k=2/(n+1))",
                    "momentumM1": "📈 Prix au-dessus de EMA5 M1" if m1_above_ema else "📉 Prix sous EMA5 M1"
                },
                "patternM1": pattern_m1,
                "dernieresBougies": [
                    {"datetime": c.datetime, "open": c.open, "high": c.high, "low": c.low, "close": c.close}
                    for c in m1_candles[:5]
                ]
            }
        }

    def filter_signal(self, data: Dict) -> Dict:
        """Applique le filtre de signal (score 0-10, rejet si < 8)"""
        poc_ctx = data.get("pocketOptionContext", {})
        m5_data = data.get("m5Data", {})
        m1_data = data.get("m1Data", {})

        aligned = "ALIGNÉ" in poc_ctx.get("alignementM5_M1", "")
        action = poc_ctx.get("actionRecommandee", "")
        is_bullish = "CALL" in action
        is_bearish = "PUT" in action
        should_trade = action != "ATTENDRE"

        m5_rsi_val = float(m5_data.get("indicateurs", {}).get("RSI14", {}).get("valeur", 0))
        m1_rsi_val = float(m1_data.get("indicateurs", {}).get("RSI7", {}).get("valeur", 0))
        macd_str = m5_data.get("indicateurs", {}).get("MACD", {}).get("interpretation", "")
        hist_growing = m5_data.get("indicateurs", {}).get("MACD", {}).get("histGrowing", False)
        macd_bull = "haussier" in macd_str.lower()
        macd_bear = "baissier" in macd_str.lower()
        atr_float = float(m5_data.get("indicateurs", {}).get("ATR14", 0))
        obstacle = "⚠️" in m5_data.get("niveauxSR", {}).get("alerteObstacle", "")

        # Filtre ATR trop faible
        if atr_float < ATR_MIN_PIPS:
            poc_ctx["filtreSignal"] = "🚫 REJETÉ — ATR trop faible (marché flat OTC)"
            poc_ctx["raisonFiltre"] = f"ATR = {(atr_float * 10000):.1f} pips < seuil minimum de 3 pips."
            poc_ctx["actionRecommandee"] = "ATTENDRE"
            poc_ctx["scoreConfianceGlobal"] = "0%"
            poc_ctx["signalForce"] = 0
            poc_ctx["signalForceLabel"] = "🚫 0/10 — Rejet ATR"
            return data

        # Calcul du score
        signal_score = 0

        # Critère 1 — Alignement M5/M1 (poids fort)
        signal_score += 3 if aligned else -3

        # Critère 2 — RSI M5 dans zone favorable
        if is_bullish and 50 < m5_rsi_val < 68:
            signal_score += 2
        elif is_bearish and 32 < m5_rsi_val < 50:
            signal_score += 2
        elif m5_rsi_val > 75 or m5_rsi_val < 25:
            signal_score -= 2

        # Critère 3 — MACD M5 + histogramme croissant
        if is_bullish and macd_bull and hist_growing:
            signal_score += 2
        elif is_bearish and macd_bear and not hist_growing:
            signal_score += 2
        elif is_bullish and macd_bull and not hist_growing:
            signal_score += 1
        elif is_bearish and macd_bear and hist_growing:
            signal_score += 1

        # Critère 4 — RSI M1 dans sens du trade
        if (is_bullish and m1_rsi_val > 50) or (is_bearish and m1_rsi_val < 50):
            signal_score += 1

        # Critère 5 — Pas d'obstacle S/R
        signal_score += 1 if not obstacle else -1

        # Critère 6 — ATR suffisant
        if atr_float > 0.0005:
            signal_score += 1

        # Clamp score
        final_score = max(0, min(signal_score, 10))

        # Application du filtre
        if not should_trade or not aligned:
            filtre_signal = "🚫 ENTRÉE BLOQUÉE — Pas d'alignement M5/M1"
            raison_filtre = "M5 et M1 indiquent des directions opposées."
            action_finale = "ATTENDRE"
        elif final_score < MIN_SIGNAL_SCORE:
            filtre_signal = f"⏳ SIGNAL INSUFFISANT — Score {final_score}/10 (minimum: 8/10)"
            raison_filtre = f"Score de confiance trop faible ({final_score}/10)."
            action_finale = "ATTENDRE"
        else:
            filtre_signal = f"✅ ENTRÉE AUTORISÉE — {action} (Score: {final_score}/10)"
            raison_filtre = f"Signal fiable. MACD histogramme {'croissant' if hist_growing else 'décroissant'}. ATR = {(atr_float * 10000):.1f} pips."
            action_finale = action

        poc_ctx["filtreSignal"] = filtre_signal
        poc_ctx["raisonFiltre"] = raison_filtre
        poc_ctx["actionRecommandee"] = action_finale
        poc_ctx["signalForce"] = final_score
        poc_ctx["signalForceLabel"] = f"{'✅' if final_score >= 8 else '⚠️' if final_score >= 5 else '🚫'} {final_score}/10"
        poc_ctx["scoreConfianceGlobal"] = f"{round((final_score / 10) * 95)}%"

        # ATR analyse
        poc_ctx["atrAnalyse"] = {
            "valeur": f"{atr_float:.5f}",
            "enPips": f"{(atr_float * 10000):.1f} pips",
            "seuilMinimum": f"{(ATR_MIN_PIPS * 10000):.1f} pips",
            "statut": (
                "✅ Volatilité élevée — trade favorable" if atr_float > 0.0005
                else "🟡 Volatilité modérée" if atr_float >= ATR_MIN_PIPS
                else "🚫 Volatilité trop faible — trade interdit"
            )
        }

        return data

    async def call_ai_agent(self, session: aiohttp.ClientSession, agent_name: str,
                           model: str, api_key: str, data: Dict, prompt: str) -> str:
        """Appelle un agent IA avec gestion des différents providers (OpenRouter, Groq, Google)"""
        if not api_key:
            return f"Erreur: Clé API manquante pour {agent_name}"

        # Détermination du provider
        is_google = "models/gemma" in model.lower() or "gemini" in model.lower()
        is_groq = "api.groq.com" in model.lower() or "qwen" in model.lower()
        
        # Headers de base
        headers = {"Content-Type": "application/json"}
        
        if is_google:
            # Google AI Studio API (Gemini/Gemma)
            url = f"https://generativelanguage.googleapis.com/v1beta/{model}:generateContent?key={api_key}"
            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [{"text": f"{prompt}\n\nDONNÉES JSON:\n{json.dumps(data, indent=2, ensure_ascii=False)}"}]
                }],
                "generationConfig": {
                    "temperature": 0.1,
                    "topP": 0.95,
                    "maxOutputTokens": 1024
                }
            }
        else:
            # OpenAI-compatible APIs (OpenRouter, Groq)
            if "deepseek" in model.lower():
                url = "https://openrouter.ai/api/v1/chat/completions"
                headers["Authorization"] = f"Bearer {api_key}"
                headers["HTTP-Referer"] = "https://github.com/peal-trader" # Optionnel pour OpenRouter
            else:
                url = "https://api.groq.com/openai/v1/chat/completions"
                headers["Authorization"] = f"Bearer {api_key}"

            system_prompts = {
                "DeepSeek R1": "Tu es un Analyste Technique M5 expert. Tu analyses UNIQUEMENT la tendance M5 (MA, RSI14, MACD).",
                "Qwen3-32B": "Tu es un Sniper d'Entrée M1 expert. Tu analyses UNIQUEMENT le signal M1 (RSI7, EMA5, pattern bougie).",
                "Gemma4-31B": "Tu es un Risk Manager OTC expert. Tu évalues UNIQUEMENT le risque : ATR, S/R, score signal."
            }

            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompts.get(agent_name, "")},
                    {"role": "user", "content": prompt.format(data=json.dumps(data, indent=2, ensure_ascii=False))}
                ],
                "temperature": 0.1
            }

        try:
            async with session.post(url, headers=headers, json=payload) as response:
                result = await response.json()
                if response.status != 200:
                    error_msg = result.get("error", {}).get("message", "Erreur inconnue")
                    return f"Erreur API ({response.status}): {error_msg}"
                
                if is_google:
                    return result.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "Erreur format Google")
                else:
                    return result.get("choices", [{}])[0].get("message", {}).get("content", "Erreur format OpenAI")
        except Exception as e:
            return f"Erreur exception IA: {str(e)}"

    async def run_agents(self, data: Dict) -> Dict:
        """Exécute les 3 agents IA en parallèle"""
        # Prompts pour chaque agent
        prompts = {
            "DeepSeek R1": """
Tu es un Analyste Technique Senior spécialisé dans la lecture des indicateurs M5 pour Pocket Option OTC EUR/USD.

DONNÉES:
{data}

Formate ta réponse:
## 📊 ANALYSE TECHNIQUE M5
### Tendance M5
- MA5/MA10/MA20 : direction
- RSI(14) : carburant ?
- MACD : histogramme croissant/décroissant ?
### Verdict
| Tendance M5 | HAUSSIER/BAISSIER |
| RSI | Suffisant/Extrême |
| MACD | Croissant/Décroissant |
| Score M5 | X/10 |
| Recommandation | CALL/PUT/ATTENDRE |
""",
            "Qwen3-32B": """
Tu es un Sniper d'Entrée M1 spécialisé dans le timing précis.

DONNÉES:
{data}

Formate ta réponse:
## 🕯️ SIGNAL D'ENTRÉE M1
### Momentum M1
- RSI(7) : valeur
- Prix vs EMA5 : au-dessus/en-dessous ?
### Verdict
| Signal M1 | HAUSSIER/BAISSIER |
| RSI7 | Valeur |
| EMA5 | Prix au-dessus/en-dessous |
| Score M1 | X/10 |
| Recommandation | CALL/PUT/ATTENDRE |
""",
            "Gemma4-31B": """
Tu es un Risk Manager OTC spécialisé dans le risque.

DONNÉES:
{data}

Formate ta réponse:
## ⚠️ RISK MANAGER OTC
### Analyse
- ATR : X pips
- Obstacles S/R : Oui/Non
### Verdict
| ATR | X pips |
| % Capital | X% |
| Score | X/10 |
| Verdict | TRADE AUTORISÉ/REJETÉ |
"""
        }

        # Configuration des agents
        agents = [
            ("DeepSeek R1", "deepseek/deepseek-r1", OPENROUTER_API_KEY, prompts["DeepSeek R1"]),
            ("Qwen3-32B", "qwen/qwen3-32b", GROQ_API_KEY, prompts["Qwen3-32B"]),
            ("Gemma4-31B", "models/gemma-4-31b-it", GEMINI_API_KEY, prompts["Gemma4-31B"])
        ]

        async with aiohttp.ClientSession() as session:
            tasks = [
                self.call_ai_agent(session, name, model, key, data, prompt.format(data=json.dumps(data, indent=2)))
                for name, model, key, prompt in agents
            ]
            results = await asyncio.gather(*tasks)

        return {
            "agentOutputs": [
                {"agent": name, "output": result}
                for (name, _, _, _), result in zip(agents, results)
            ]
        }

    def consensus_vote(self, agent_outputs: List[Dict]) -> Dict:
        """Vote 2/3 pour le consensus"""
        votes = []
        for output in agent_outputs:
            text = output.get("output", "")
            action = "ATTENDRE"
            if re.search(r"\bCALL\b", text):
                action = "CALL"
            elif re.search(r"\bPUT\b", text):
                action = "PUT"
            votes.append({"agent": output.get("agent", ""), "action": action})

        call_votes = sum(1 for v in votes if v["action"] == "CALL")
        put_votes = sum(1 for v in votes if v["action"] == "PUT")
        attend_votes = sum(1 for v in votes if v["action"] == "ATTENDRE")

        if call_votes >= 2:
            verdict = "CALL 📈"
            valide = True
            raison = f"{call_votes}/3 agents confirment CALL."
        elif put_votes >= 2:
            verdict = "PUT 📉"
            valide = True
            raison = f"{put_votes}/3 agents confirment PUT."
        else:
            verdict = "ATTENDRE ⏳"
            valide = False
            raison = f"Pas de consensus (CALL:{call_votes} PUT:{put_votes} ATTENDRE:{attend_votes})."

        return {
            "consensusIA": {
                "votes": {"CALL": call_votes, "PUT": put_votes, "ATTENDRE": attend_votes},
                "verdict": verdict,
                "valide": valide,
                "raison": raison,
                "modelesConsultes": [v["agent"] for v in votes]
            }
        }

    def format_discord_message(self, data: Dict) -> str:
        """Formate le message Discord"""
        consensus = data.get("consensusIA", {})
        poc_ctx = data.get("pocketOptionContext", {})
        m5_data = data.get("m5Data", {})
        m1_data = data.get("m1Data", {})

        verdict_emoji = "🟢" if "CALL" in consensus.get("verdict", "") else "🔴" if "PUT" in consensus.get("verdict", "") else "⚪"

        now = datetime.now()
        time_str = now.strftime("%d/%m/%Y %H:%M:%S")

        votes_str = f"CALL:{consensus.get('votes', {}).get('CALL', 0)} | PUT:{consensus.get('votes', {}).get('PUT', 0)} | ATTENDRE:{consensus.get('votes', {}).get('ATTENDRE', 0)}"

        agents_resume = "\n".join([
            f"{'🟢' if a.get('action') == 'CALL' else '🔴' if a.get('action') == 'PUT' else '⚪'} **{a.get('agent')}** → {a.get('action')}"
            for a in data.get("agentOutputs", [])
        ])

        message = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 **PEAL TRADER v2** | EUR/USD — Pocket Option
🕐 {time_str} (Heure Bénin)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 🗳️ CONSENSUS IA (Vote 2/3)
{verdict_emoji} **Verdict : {consensus.get("verdict", "ATTENDRE")}**
📊 Votes : {votes_str}
📝 {consensus.get("raison", "")}

### 🤖 Votes Individuels
{agents_resume}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 📊 DONNÉES TECHNIQUES
| Indicateur | Valeur |
|---|---|
| **Signal Force** | {poc_ctx.get("signalForceLabel", "N/A")} |
| **Score Confiance** | {poc_ctx.get("scoreConfianceGlobal", "N/A")} |
| **Alignement M5/M1** | {poc_ctx.get("alignementM5_M1", "N/A")} |
| **ATR M5** | {data.get("pocketOptionContext", {}).get("atrAnalyse", {}).get("enPips", "N/A")} |
| **RSI M5** | {m5_data.get("indicateurs", {}).get("RSI14", {}).get("valeur", "N/A")} |
| **MACD M5** | {m5_data.get("indicateurs", {}).get("MACD", {}).get("interpretation", "N/A")} |
| **RSI M1** | {m1_data.get("indicateurs", {}).get("RSI7", {}).get("valeur", "N/A")} |
| **EMA5 M1** | {m1_data.get("indicateurs", {}).get("EMA5_M1", "N/A")} |
| **Expiry** | {poc_ctx.get("expiryRecommande", "N/A")} |

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

## 🎲 SIGNAL POCKET OPTION
| Action | Expiry | Confiance |
|---|---|---|
| **{consensus.get("verdict", "ATTENDRE")}** | {poc_ctx.get("expiryRecommande", "—")} | {poc_ctx.get("scoreConfianceGlobal", "—")} |

> 💡 {poc_ctx.get("raisonFiltre", "")}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️ *Analyse algorithmique v2 — pas un conseil financier.*
"""
        return message.strip()

    async def send_discord(self, message: str) -> bool:
        """Envoie le message sur Discord"""
        payload = {
            "username": "🤖 PEAL TRADER v2 — Pocket Option",
            "avatar_url": "https://cdn.discordapp.com/emojis/forex.png",
            "embeds": [{
                "title": "📊 Signal EUR/USD — Consensus 3 IA | M5+M1 | Vote 2/3",
                "description": message,
                "color": 15844367,
                "footer": {"text": "PEAL TRADER v2 by Elisé • EMA vraie + ATR filter + Vote 2/3"},
                "timestamp": datetime.now(timezone.utc).isoformat()
            }]
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(DISCORD_WEBHOOK_URL, json=payload) as response:
                    return response.status == 204
        except Exception as e:
            print(f"Erreur Discord: {e}")
            return False

    async def run(self):
        """Exécute le workflow complet"""
        print("🤖 PEAL TRADER v2 - Démarrage...")

        # 1. Fetch data
        print("📊 Récupération des données...")
        data = await self.fetch_all_data()

        # 2. Calculate indicators
        print("⚙️ Calcul des indicateurs...")
        indicators = self.calculate_indicators(data)

        # 3. Filter signal
        print("🎯 Filtrage du signal...")
        filtered = self.filter_signal(indicators)

        # 4. Run AI agents (skip if signal rejected)
        if filtered["pocketOptionContext"]["actionRecommandee"] != "ATTENDRE":
            print("🤖 Exécution des agents IA...")
            agent_results = await self.run_agents(filtered)
            filtered.update(agent_results)

            # 5. Consensus vote
            print("🗳️ Vote consensus...")
            consensus = self.consensus_vote(filtered["agentOutputs"])
            filtered.update(consensus)
        else:
            print("⏳ Signal rejeté - skip agents IA")
            filtered["consensusIA"] = {
                "votes": {"CALL": 0, "PUT": 0, "ATTENDRE": 3},
                "verdict": "ATTENDRE ⏳",
                "valide": False,
                "raison": "Signal rejeté par les filtres automatiques."
            }

        # 6. Format and send Discord
        print("📨 Envoi Discord...")
        message = self.format_discord_message(filtered)
        success = await self.send_discord(message)

        if success:
            print("✅ Message Discord envoyé avec succès!")
        else:
            print("❌ Erreur lors de l'envoi Discord")

        # Return final result
        return filtered


# ─────────────────────────────────────────────────────────────────────────────
# MAIN - SCHEDULER
# ─────────────────────────────────────────────────────────────────────────────
async def main():
    """Fonction principale avec scheduler"""
    trader = PealTraderV2()

    # Exécution immédiate
    await trader.run()

    # Scheduler toutes les 5 minutes (optionnel)
    print("\n⏱️ Scheduler activé - exécution toutes les 5 minutes...")
    print("Appuyez sur Ctrl+C pour arrêter\n")

    while True:
        await asyncio.sleep(300)  # 5 minutes
        await trader.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Arrêt du trader...")
