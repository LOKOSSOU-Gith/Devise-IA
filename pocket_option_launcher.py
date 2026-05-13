from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.edge.options import Options
from webdriver_manager.microsoft import EdgeChromiumDriverManager
import time

def launch_pocket_option():
    edge_options = Options()
    edge_options.use_chromium = True
    
    try:
        print("Téléchargement du pilote Edge...")
        service = Service(EdgeChromiumDriverManager().install())
        print("Lancement de Microsoft Edge...")
        driver = webdriver.Edge(service=service, options=edge_options)
        driver.maximize_window()
        print("Accès à Pocket Option...")
        driver.get("https://pocketoption.com")
        print("Le navigateur restera ouvert pendant 10 secondes...")
        time.sleep(10)
    except Exception as e:
        print(f"Erreur: {e}")
    finally:
        input("Appuyez sur Entrée pour fermer le navigateur...")
        driver.quit()
        print("Navigateur fermé.")

if __name__ == "__main__":
    launch_pocket_option()
