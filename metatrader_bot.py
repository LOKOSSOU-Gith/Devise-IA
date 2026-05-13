import os
import time
import subprocess
from pywinauto import Application
import pyautogui
import mss
import cv2
import numpy as np

# Configuration
MT5_PATH = r"C:\Program Files\MetaTrader 5\terminal64.exe"
SCREENSHOT_DIR = "screenshots"

if not os.path.exists(SCREENSHOT_DIR):
    os.makedirs(SCREENSHOT_DIR)

def launch_metatrader():
    print(f"🚀 Lancement de MetaTrader 5 depuis {MT5_PATH}...")
    try:
        # Lancer le processus
        subprocess.Popen([MT5_PATH])
        
        # Attendre que la fenêtre apparaisse
        print("⏳ Attente de l'ouverture de la fenêtre...")
        time.sleep(10) # Attente initiale
        
        # Tentative de connexion à l'application avec pywinauto
        app = Application(backend="uia").connect(path=MT5_PATH, timeout=20)
        main_window = app.window(title_re=".*MetaTrader 5.*")
        main_window.set_focus()
        print("✅ MetaTrader 5 est ouvert et au premier plan.")
        return app, main_window
    except Exception as e:
        print(f"❌ Erreur lors du lancement de MetaTrader: {e}")
        return None, None

def take_screenshot(name="mt5_screen.png"):
    print(f"📸 Capture d'écran : {name}...")
    with mss.mss() as sct:
        # Capture tout l'écran
        monitor = sct.monitors[1]
        sct_img = sct.grab(monitor)
        
        # Convertir en format OpenCV
        img = np.array(sct_img)
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
        
        file_path = os.path.join(SCREENSHOT_DIR, name)
        cv2.imwrite(file_path, img)
        print(f"✅ Capture sauvegardée dans {file_path}")
        return file_path

if __name__ == "__main__":
    app, win = launch_metatrader()
    if win:
        # Attendre un peu que le graphique se charge
        time.sleep(5)
        take_screenshot("startup_check.png")
        print("🤖 Robot prêt pour l'analyse (Etape 1 terminée).")
    else:
        print("⚠️ Impossible de continuer sans la fenêtre MetaTrader.")
