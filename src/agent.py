"""
SECOP II — Agente de Identificación de Oportunidades
Scraper con Playwright + scoring con Claude API
"""

import os
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
import anthropic
from notify import send_email_alert, send_telegram_alert

# ── Logging ──────────────────────────────────────────────────────────────────
Path("state").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("state/secop_run.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ── Configuración desde variables de entorno ──────────────────────────────────
CONFIG = {
    "sector":      os.getenv("SECOP_SECTOR", "Tecnologías de la información (TI)"),
    "zonas":       os.getenv("SECOP_ZONAS", "Bogotá D.C.,Santander").split(","),
    "keywords":    os.getenv("SECOP_KEYWORDS", "software, sistemas de información, desarrollo"),
    "modalidad":   os.getenv("SECOP_MODALIDAD", ""),
    "cuantia_min": os.getenv("SECOP_CUANTIA_MIN", "0"),
    "score_min":   int(os.getenv("SECOP_SCORE_MIN", "55")),
    "force_notify": os.getenv("FORCE_NOTIFY", "false").lower() == "true",
    "dias_atras":  int(os.getenv("SECOP_DIAS_ATRAS", "7")),
}

SECOP_BASE = "https://community.secop.gov.co/Public/Tendering/OpportunityList/Index"
STATE_FILE = Path("state/seen_ids.json")
OUTPUT_FILE = Path("state/oportunidades_encontradas.json")


# ── Gestión de estado (IDs ya notificados) ────────────────────────────────────
def load_seen_ids() -> set:
    if STATE_FILE.exists():
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("ids", []))
    return set()


def save_seen_ids(ids: set):
    STATE_FILE.write_text(
        json.dumps({"ids": list(ids), "updated_at": datetime.utcnow().isoformat()},
                   ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


# ── Scraping SECOP II ─────────────────────────────────────────────────────────
def scrape_secop(zona: str) -> list[dict]:
    """
    Navega SECOP II aplicando filtros y extrae los procesos disponibles.
    Retorna lista de dicts con los datos básicos de cada proceso.
    """
    procesos = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="es-CO",
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        page.set_default_timeout(30000)

        log.info(f"Navegando a SECOP II para zona: {zona}")

        try:
            page.goto(SECOP_BASE, wait_until="domcontentloaded")
            page.wait_for_timeout(3000)

            # ── Aplicar filtro de departamento ────────────────────────────────
            try:
                dept_select = page.locator("select[name*='Department'], select[id*='Department'], select[id*='department']").first
                if dept_select.count() > 0:
                    dept_select.select_option(label=zona)
                    page.wait_for_timeout(1500)
                    log.info(f"Filtro de departamento aplicado: {zona}")
            except Exception as e:
                log.warning(f"No se pudo aplicar filtro de departamento: {e}")

            # ── Aplicar filtro de fechas ──────────────────────────────────────
            try:
                fecha_desde = (datetime.now() - timedelta(days=CONFIG["dias_atras"])).strftime("%d/%m/%Y")
                date_inputs = page.locator("input[type='text'][id*='date'], input[placeholder*='fecha'], input[placeholder*='DD/MM']")
                if date_inputs.count() >= 1:
                    date_inputs.first.fill(fecha_desde)
                    page.wait_for_timeout(800)
            except Exception as e:
                log.warning(f"No se pudo aplicar filtro de fecha: {e}")

            # ── Ejecutar búsqueda ─────────────────────────────────────────────
            try:
                search_btn = page.locator("button:has-text('Buscar'), input[type='submit'][value*='Buscar'], button[type='submit']").first
                search_btn.click()
                page.wait_for_load_state("networkidle", timeout=15000)
                page.wait_for_timeout(2000)
            except Exception as e:
                log.warning(f"No se encontró botón de búsqueda: {e}")

            # ── Extraer tarjetas de procesos ──────────────────────────────────
            # SECOP II usa diferentes selectores según la versión del portal
            selectors = [
                ".notice-card",
                ".opportunity-card",
                ".process-item",
                "tr.grid-row",
                "[class*='notice']",
                "[class*='opportunity']",
            ]

            cards = []
            for sel in selectors:
                found = page.locator(sel)
                if found.count() > 0:
                    cards = found.all()
                    log.info(f"Encontradas {len(cards)} tarjetas con selector: {sel}")
                    break

            if not cards:
                log.warning("No se encontraron tarjetas. Intentando extraer tabla completa.")
                # Fallback: extraer todo el texto estructurado de la página
                content = page.inner_text("main, #content, .main-content, body")
                return _parse_raw_content(content, zona)

            for card in cards[:30]:  # Máximo 30 por zona
                try:
                    texto = card.inner_text()
                    href  = ""
                    link  = card.locator("a").first
                    if link.count() > 0:
                        href = link.get_attribute("href") or ""
                        if href and not href.startswith("http"):
                            href = "https://community.secop.gov.co" + href

                    procesos.append({
                        "zona": zona,
                        "texto_raw": texto.strip(),
                        "url": href,
                        "scraped_at": datetime.utcnow().isoformat(),
                    })
                except Exception:
                    continue

        except PlaywrightTimeout:
            log.error("Timeout navegando SECOP II")
        except Exception as e:
            log.error(f"Error en scraping: {e}")
        finally:
            browser.close()

    log.info(f"Procesos crudos extraídos para {zona}: {len(procesos)}")
    return procesos


def _parse_raw_content(content: str, zona: str) -> list[dict]:
    """Fallback: divide el contenido crudo en bloques por proceso."""
    bloques = []
    lines = [l.strip() for l in content.split("\n") if len(l.strip()) > 20]
    chunk, chunks = [], []
    for line in lines:
        chunk.append(line)
        if len(chunk) >= 8:
            chunks.append("\n".join(chunk))
            chunk = []
    if chunk:
        chunks.append("\n".join(chunk))
    for c in chunks[:20]:
        bloques.append({"zona": zona, "texto_raw": c, "url": SECOP_BASE, "scraped_at": datetime.utcnow().isoformat()})
    return bloques


# ── Análisis con Claude API ───────────────────────────────────────────────────
def analizar_con_claude(procesos_raw: list[dict]) -> list[dict]:
    """
    Envía los procesos crudos a Claude para parsear y puntuar cada uno
    según el perfil de la empresa configurado.
    """
    if not procesos_raw:
        return []

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    system_prompt = f"""Eres un agente experto en contratación pública colombiana (SECOP II).
Recibirás bloques de texto extraídos del portal SECOP II y debes:
1. Identificar si el bloque corresponde a un proceso de contratación real.
2. Extraer los campos estructurados.
3. Asignar un score de afinidad (0-100) según el perfil de la empresa.

PERFIL DE LA EMPRESA:
- Sector: {CONFIG['sector']}
- Palabras clave de interés: {CONFIG['keywords']}
- Zonas: {', '.join(CONFIG['zonas'])}

Responde SOLO con JSON válido, sin backticks. Formato:
{{
  "procesos": [
    {{
      "id": "identificador único del proceso o generado",
      "entidad": "nombre entidad contratante",
      "objeto": "descripción del objeto del contrato",
      "departamento": "departamento/ciudad",
      "modalidad": "modalidad de contratación",
      "estado": "estado del proceso",
      "cuantia": "valor en COP o 'No especificado'",
      "fecha_publicacion": "YYYY-MM-DD o vacío",
      "fecha_cierre": "YYYY-MM-DD o vacío",
      "url": "url del proceso",
      "score": 75,
      "razonamiento": "por qué es relevante o no para el perfil",
      "es_valido": true
    }}
  ]
}}
Si un bloque NO es un proceso de contratación, incluirlo con es_valido: false y score: 0."""

    # Agrupa en lotes de 5 para no saturar el contexto
    oportunidades = []
    lotes = [procesos_raw[i:i+5] for i in range(0, len(procesos_raw), 5)]

    for i, lote in enumerate(lotes):
        log.info(f"Analizando lote {i+1}/{len(lotes)} con Claude...")
        contenido = "\n\n---PROCESO---\n".join(
            f"URL: {p['url']}\nZona: {p['zona']}\nContenido:\n{p['texto_raw']}"
            for p in lote
        )

        try:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2000,
                system=system_prompt,
                messages=[{"role": "user", "content": f"Analiza estos procesos:\n\n{contenido}"}],
            )
            raw = response.content[0].text.strip()
            raw = raw.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(raw)
            for proc in parsed.get("procesos", []):
                if proc.get("es_valido") and proc.get("score", 0) >= CONFIG["score_min"]:
                    oportunidades.append(proc)
        except json.JSONDecodeError as e:
            log.error(f"Error parseando respuesta Claude: {e}")
        except Exception as e:
            log.error(f"Error llamando Claude API: {e}")

        time.sleep(1)  # Rate limiting

    log.info(f"Oportunidades calificadas encontradas: {len(oportunidades)}")
    return oportunidades


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    log.info("=" * 60)
    log.info(f"Iniciando agente SECOP II — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    log.info(f"Config: sector={CONFIG['sector']}, zonas={CONFIG['zonas']}, score_min={CONFIG['score_min']}")
    log.info("=" * 60)

    # Cargar IDs ya notificados
    seen_ids = load_seen_ids()
    log.info(f"IDs previos en estado: {len(seen_ids)}")

    # Scraping por cada zona
    todos_raw = []
    for zona in CONFIG["zonas"]:
        zona = zona.strip()
        if zona:
            raw = scrape_secop(zona)
            todos_raw.extend(raw)
            time.sleep(2)

    if not todos_raw:
        log.warning("No se extrajeron procesos. Finalizando.")
        return

    # Análisis con Claude
    oportunidades = analizar_con_claude(todos_raw)

    # Filtrar ya notificados
    nuevas = [o for o in oportunidades if o.get("id") not in seen_ids]
    log.info(f"Oportunidades nuevas (no notificadas antes): {len(nuevas)}")

    # Guardar resultados
    OUTPUT_FILE.write_text(
        json.dumps({"run_at": datetime.utcnow().isoformat(), "oportunidades": nuevas},
                   ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    # Notificar si hay nuevas
    if nuevas or CONFIG["force_notify"]:
        send_email_alert(nuevas if nuevas else oportunidades)
        send_telegram_alert(nuevas if nuevas else oportunidades)

        # Actualizar estado
        nuevos_ids = {o["id"] for o in nuevas if o.get("id")}
        seen_ids.update(nuevos_ids)
        # Mantener solo los últimos 500 IDs para no crecer indefinidamente
        if len(seen_ids) > 500:
            seen_ids = set(list(seen_ids)[-500:])
        save_seen_ids(seen_ids)
        log.info(f"Estado actualizado con {len(nuevos_ids)} nuevos IDs.")
    else:
        log.info("Sin oportunidades nuevas. No se enviaron alertas.")

    log.info("Agente finalizado correctamente.")


if __name__ == "__main__":
    main()
