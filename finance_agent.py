import torch
import torch.nn as nn
import torch.optim as optim
import yfinance as yf
import pandas as pd
import numpy as np
import json
import os
from datetime import datetime
import asyncio
import aiohttp

# --- Configuration & API Keys (Inspiré de peal_trader_v2) ---
# En production, utilisez des variables d'environnement
OPENROUTER_API_KEY = "" # A remplir par l'utilisateur
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1434845047949365250/g1W-q4n5c0w7lX5gdBHZlUz2UXm4lT0b2_MKyR1thZoj2bei2yCJphJY-Qf9P4RvJyoU"

# --- Neural Network for Local Learning ---
class FinanceBrain(nn.Module):
    def __init__(self, input_size, hidden_size, output_size):
        super(FinanceBrain, self).__init__()
        self.network = nn.Sequential(
            nn.Linear(input_size, hidden_size),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_size, hidden_size // 2),
            nn.ReLU(),
            nn.Linear(hidden_size // 2, output_size)
        )
        
    def forward(self, x):
        return self.network(x)

# --- Agentic Finance System ---
class AgenticFinanceIA:
    def __init__(self, symbols=["GC=F", "EURUSD=X", "BTC-USD"]):
        self.symbols = symbols
        self.memory_path = "finance_memory.json"
        self.brain_path = "finance_brain.pth"
        self.input_size = 24 # 24 dernières heures
        self.hidden_size = 64
        self.output_size = 1 # Prédiction du prochain prix
        
        self.model = FinanceBrain(self.input_size, self.hidden_size, self.output_size)
        self.optimizer = optim.Adam(self.model.parameters(), lr=0.005)
        self.criterion = nn.MSELoss()
        
        self.load_brain()
        self.memory = self.load_memory()

    def load_brain(self):
        if os.path.exists(self.brain_path):
            try:
                self.model.load_state_dict(torch.load(self.brain_path, weights_only=True))
                print("🧠 Brain loaded successfully.")
            except Exception as e:
                print(f"⚠️ Error loading brain: {e}")
            
    def save_brain(self):
        torch.save(self.model.state_dict(), self.brain_path)
        
    def load_memory(self):
        if os.path.exists(self.memory_path):
            with open(self.memory_path, 'r') as f:
                return json.load(f)
        return {"history": [], "stats": {"errors": {}}, "knowledge_base": {}}

    def save_memory(self):
        with open(self.memory_path, 'w') as f:
            json.dump(self.memory, f, indent=4)

    def download_data(self, symbol):
        ticker = yf.Ticker(symbol)
        data = ticker.history(period="1mo", interval="1h")
        news = ticker.news
        return data, news

    async def get_llm_analysis(self, symbol, news_headlines, technical_data):
        """Utilise un LLM pour synthétiser les actualités et les données techniques."""
        if not OPENROUTER_API_KEY:
            return "Analyse LLM non disponible (Clé API manquante)."

        prompt = f"""
        En tant qu'analyste financier expert, analyse les données suivantes pour {symbol}:
        
        ACTUALITÉS RÉCENTES:
        {news_headlines}
        
        DONNÉES TECHNIQUES:
        {technical_data}
        
        Donne une synthèse concise (3-4 phrases) sur le sentiment du marché et les risques potentiels.
        """
        
        payload = {
            "model": "google/gemini-2.0-pro-exp-02-05:free",
            "messages": [{"role": "user", "content": prompt}]
        }
        
        headers = {
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json"
        }
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload) as response:
                    result = await response.json()
                    return result['choices'][0]['message']['content']
            except Exception as e:
                return f"Erreur LLM: {e}"

    def learn(self, symbol):
        print(f"📉 Apprentissage en cours pour {symbol}...")
        data, _ = self.download_data(symbol)
        if len(data) < self.input_size + 1:
            return f"❌ Pas assez de données pour {symbol}."
            
        prices = data['Close'].values.flatten()
        mean = prices.mean()
        std = prices.std()
        norm_prices = (prices - mean) / (std + 1e-8)
        
        self.model.train()
        total_loss = 0
        epochs = 10
        
        for epoch in range(epochs):
            epoch_loss = 0
            for i in range(len(norm_prices) - self.input_size):
                inputs = torch.tensor(norm_prices[i:i+self.input_size]).float()
                target = torch.tensor([norm_prices[i+self.input_size]]).float()
                
                self.optimizer.zero_grad()
                prediction = self.model(inputs)
                loss = self.criterion(prediction, target)
                loss.backward()
                self.optimizer.step()
                epoch_loss += loss.item()
            total_loss += (epoch_loss / (len(norm_prices) - self.input_size))
            
        avg_loss = total_loss / epochs
        if symbol not in self.memory["stats"]["errors"]:
            self.memory["stats"]["errors"][symbol] = []
        self.memory["stats"]["errors"][symbol].append({
            "loss": avg_loss, 
            "date": datetime.now().isoformat()
        })
        
        self.save_brain()
        self.save_memory()
        return f"✅ Apprentissage terminé pour {symbol}. Erreur moyenne: {avg_loss:.6f}"

    async def analyze_asset(self, symbol):
        data, news = self.download_data(symbol)
        prices = data['Close'].values.flatten()
        
        mean = prices.mean()
        std = prices.std()
        norm_prices = (prices - mean) / (std + 1e-8)
        
        inputs = torch.tensor(norm_prices[-self.input_size:]).float()
        
        self.model.eval()
        with torch.no_grad():
            norm_prediction = self.model(inputs).item()
            
        prediction = (norm_prediction * std) + mean
        current_price = prices[-1]
        
        trend = "HAUSSIER" if prediction > current_price else "BAISSIER"
        change_pct = ((prediction - current_price) / current_price) * 100
        
        # Collecte des titres d'actualités
        headlines = "\n".join([n['content']['title'] for n in news[:5]]) if news else "Aucune actualité."
        
        # Synthèse LLM
        tech_summary = f"Prix Actuel: {current_price:.4f}, Prédiction: {prediction:.4f}, Tendance: {trend}"
        ai_insight = await self.get_llm_analysis(symbol, headlines, tech_summary)
        
        # Confiance
        hist_errors = [e['loss'] for e in self.memory["stats"]["errors"].get(symbol, [])[-10:]]
        avg_hist_error = np.mean(hist_errors) if hist_errors else 1.0
        confidence = 1.0 / (1.0 + avg_hist_error)
        
        return {
            "symbol": symbol,
            "current_price": float(current_price),
            "predicted_price": float(prediction),
            "trend": trend,
            "change_pct": float(change_pct),
            "confidence": float(confidence),
            "ai_insight": ai_insight,
            "headlines": headlines
        }

    async def send_discord_report(self, results):
        now = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        
        embeds = []
        for res in results:
            emoji = "📈" if res['trend'] == "HAUSSIER" else "📉"
            embed = {
                "title": f"{emoji} {res['symbol']} - Analyse Agentique",
                "description": res['ai_insight'],
                "color": 3447003 if res['trend'] == "HAUSSIER" else 15158332,
                "fields": [
                    {"name": "Prix Actuel", "value": f"{res['current_price']:.4f}", "inline": True},
                    {"name": "Prédiction", "value": f"{res['predicted_price']:.4f}", "inline": True},
                    {"name": "Confiance", "value": f"{res['confidence']*100:.1f}%", "inline": True},
                    {"name": "Actualités", "value": res['headlines'][:250] + "..." if len(res['headlines']) > 250 else res['headlines']}
                ],
                "footer": {"text": f"Cycle {now}"}
            }
            embeds.append(embed)
            
        payload = {
            "username": "Finance Agentic IA",
            "embeds": embeds[:10] # Limite Discord
        }

        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(DISCORD_WEBHOOK_URL, json=payload) as response:
                    return response.status == 204
            except Exception as e:
                print(f"Erreur Discord: {e}")
                return False

    async def run(self):
        print("🚀 Démarrage de l'Agentic Finance IA...")
        results = []
        for symbol in self.symbols:
            learn_msg = self.learn(symbol)
            print(learn_msg)
            prediction = await self.analyze_asset(symbol)
            results.append(prediction)
            
        print("\n📊 Envoi du rapport au dashboard...")
        await self.send_discord_report(results)
        print("✨ Cycle terminé.")


if __name__ == "__main__":
    agent = AgenticFinanceIA()
    asyncio.run(agent.run())
