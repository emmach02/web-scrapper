# tracker.py
# python -m pip install selenium openpyxl pandas webdriver-manager

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import pandas as pd
import json
import time
from datetime import datetime

TRACKING_URL = "https://www.maersk.com/tracking/{}"
OUTPUT_FILE  = "resultado_tracking.xlsx"

CONTAINERS = [
    # agregá más acá
]

# O desde Excel:
# df_input = pd.read_excel("contenedores.xlsx")
# CONTAINERS = df_input["numero_tracking"].tolist()

ACTIVITY_NAMES = {
    "GATE-OUT":            "Gate out",
    "GATE-IN":             "Gate in",
    "LOAD":                "Load on vessel",
    "DISCHARG":            "Discharge",
    "CONTAINER ARRIVAL":   "Container arrival",
    "CONTAINER DEPARTURE": "Container departure",
}

def formatear_fecha(fecha_str):
    try:
        fecha = datetime.fromisoformat(fecha_str.replace("Z", ""))
        return fecha.strftime("%d/%m/%Y %H:%M")
    except:
        return fecha_str

def crear_driver():
    options = uc.ChromeOptions()
    options.add_argument("--window-size=1920,1080")

    driver = uc.Chrome(options=options, version_main=145)

    # Interceptar fetch ANTES de que cargue la página
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": """
            window.__maersk_data = null;
            const _fetch = window.fetch;
            window.fetch = async function(...args) {
                const response = await _fetch(...args);
                const url = typeof args[0] === 'string' ? args[0] : args[0].url;
                if (url && url.includes('synergy/tracking')) {
                    const clone = response.clone();
                    clone.json().then(data => {
                        window.__maersk_data = data;
                    }).catch(() => {});
                }
                return response;
            };
        """
    })
    return driver

def obtener_json_tracking(driver, numero):
    url = TRACKING_URL.format(numero)
    print(f"  → Abriendo {url}")
    driver.get(url)
    #cerrar_popup_cookies(driver)

    timeout = 40
    start   = time.time()

    while time.time() - start < timeout:
        data = driver.execute_script("return window.__maersk_data;")
        if data:
            print(f"  → Datos capturados OK")
            # Resetear para el próximo contenedor
            driver.execute_script("window.__maersk_data = null;")
            return data, None
        time.sleep(1)

    return None, "Timeout: no se encontró respuesta de la API"

def extraer_eventos(numero, data):
    filas = []
    containers = data.get("containers", [])
    if not containers:
        return filas

    container = containers[0]
    for loc in container.get("locations", []):
        ciudad   = loc.get("city", "")
        terminal = loc.get("terminal", "")

        for ev in loc.get("events", []):
            actividad = ev.get("activity", "")
            nombre    = ACTIVITY_NAMES.get(actividad, actividad.title())
            fecha     = formatear_fecha(ev.get("event_time", ""))
            tipo_hora = ev.get("event_time_type", "")
            buque     = ev.get("vessel_name", "")

            filas.append({
                "Contenedor": numero,
                "Ciudad":     ciudad,
                "Terminal":   terminal,
                "Evento":     nombre,
                "Buque":      buque,
                "Fecha":      fecha,
                "Tipo fecha": "Real" if tipo_hora == "ACTUAL" else "Estimada",
            })
    return filas

def main():
    driver = crear_driver()
    todos  = []

    for i, numero in enumerate(CONTAINERS, 1):
        print(f"\n[{i}/{len(CONTAINERS)}] {numero}")
        data, error = obtener_json_tracking(driver, numero)

        if error:
            print(f"  ⚠ {error}")
            todos.append({
                "Contenedor": numero,
                "Ciudad": None, "Terminal": None,
                "Evento": None, "Buque": None,
                "Fecha": None, "Tipo fecha": None,
                "Error": error,
            })
        else:
            filas = extraer_eventos(numero, data)
            print(f"  ✓ {len(filas)} eventos encontrados")
            todos.extend(filas)

        time.sleep(3)

    try:
        driver.quit()
    except Exception:
        pass

    df = pd.DataFrame(todos)
    df.to_excel(OUTPUT_FILE, index=False)
    print(f"\n✓ Guardado en: {OUTPUT_FILE}")
    print(df.to_string(index=False))

if __name__ == "__main__":
    main()