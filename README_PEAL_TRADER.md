# 🤖 PEAL TRADER v2 - EUR/USD [Pocket Option + Twelve Data]

Système de trading algorithmique multi-agents IA pour options binaires sur Pocket Option.

## 📋 Fonctionnalités

- **Collecte de données** : OHLCV, RSI, MACD depuis Twelve Data API
- **Indicateurs techniques** :
  - Moyennes mobiles (SMA M5, EMA vraie M1)
  - RSI (14 M5, 7 M1)
  - MACD (12/26/9)
  - ATR (14)
  - Détection supports/résistances sur les mèches
  - Patterns de bougies
- **Filtre de signal** : Score 0-10, rejet si < 8 ou ATR < 3 pips
- **3 Agents IA** :
  - **DeepSeek R1** : Analyste technique M5 (tendance)
  - **Qwen3-32B** : Sniper d'entrée M1 (timing)
  - **Gemma4-31B** : Risk Manager OTC
- **Vote 2/3** : Consensus requis pour trader
- **Notification Discord** : Envoi automatique des signaux

## 🚀 Installation

```bash
# Installer les dépendances
pip install -r requirements_peal_trader.txt

# Configurer les clés API dans le fichier peal_trader_v2.py
# - TWELVE_DATA_API_KEY (déjà configurée)
# - OPENROUTER_API_KEY (pour DeepSeek R1)
# - GROQ_API_KEY (pour Qwen3-32B)
# - GEMINI_API_KEY (pour Gemma4-31B)
```

## 📖 Utilisation

### Exécution unique
```bash
python peal_trader_v2.py
```

### Mode scheduler (toutes les 5 minutes)
```bash
python peal_trader_v2.py
```
Le script s'exécute immédiatement puis toutes les 5 minutes automatiquement.

## 🎯 Logique de Trading

### Conditions pour un signal CALL 📈
1. Alignement M5/M1 (tendance et entrée dans le même sens)
2. ATR >= 3 pips (volatilité suffisante)
3. Score >= 8/10
4. RSI M5 entre 50-68 (pas en zone extrême)
5. MACD histogramme croissant
6. Pas d'obstacle S/R proche
7. Consensus IA : 2/3 agents votent CALL

### Conditions pour un signal PUT 📉
1. Alignement M5/M1
2. ATR >= 3 pips
3. Score >= 8/10
4. RSI M5 entre 32-50
5. MACD histogramme décroissant
6. Pas d'obstacle S/R proche
7. Consensus IA : 2/3 agents votent PUT

## 📊 Indicateurs Clés

| Indicateur | Valeur | Description |
|------------|--------|-------------|
| **ATR Minimum** | 3 pips | Rejet si volatilité insuffisante |
| **Score Minimum** | 8/10 | Rejet si confiance trop faible |
| **RSI M5 Optimal** | 50-68 (CALL) / 32-50 (PUT) | Évite les zones extrêmes |
| **Expiry** | 1-5 min | Selon volatilité |

## 🔧 Configuration Discord

Le webhook Discord est pré-configuré dans le fichier. Pour le modifier :

```python
DISCORD_WEBHOOK_URL = "votre_webhook_url"
```

## ⚠️ Avertissement

Ce logiciel est fourni à titre éducatif uniquement. Le trading d'options binaires comporte des risques financiers importants. N'utilisez que de l'argent que vous pouvez vous permettre de perdre.

## 📝 Licence

Projet personnel - Usage non commercial

## 🤝 Credits

- **Auteur** : Elisé
- **Version** : 2.0
- **API** : Twelve Data, OpenRouter, Groq, Google Gemini
