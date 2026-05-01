"""
Módulo de notificaciones — Email SMTP y Telegram Bot
"""

import os
import sys
import smtplib
import logging
import urllib.request
import urllib.parse
import json
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

log = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────
def _score_color(score: int) -> str:
    if score >= 75: return "#27500A"
    if score >= 55: return "#633806"
    return "#5F5E5A"

def _score_bg(score: int) -> str:
    if score >= 75: return "#EAF3DE"
    if score >= 55: return "#FAEEDA"
    return "#F1EFE8"

def _score_label(score: int) -> str:
    if score >= 75: return "Alta afinidad"
    if score >= 55: return "Afinidad media"
    return "Afinidad baja"


# ── Email HTML ────────────────────────────────────────────────────────────────
def _build_html(oportunidades: list[dict]) -> str:
    cards_html = ""
    for op in oportunidades:
        score     = op.get("score", 0)
        s_color   = _score_color(score)
        s_bg      = _score_bg(score)
        s_label   = _score_label(score)
        url       = op.get("url", "#")
        cards_html += f"""
        <div style="background:#ffffff;border:1px solid #e0dfd7;border-radius:10px;
                    padding:20px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;">
            <div style="flex:1;">
              <div style="font-size:12px;color:#185FA5;font-weight:600;margin-bottom:4px;">
                {op.get("entidad","Entidad no identificada")}
              </div>
              <div style="font-size:15px;font-weight:600;color:#2c2c2a;line-height:1.4;margin-bottom:10px;">
                {op.get("objeto","Sin descripción")}
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span style="background:#E6F1FB;color:#0C447C;font-size:11px;padding:2px 8px;
                             border-radius:99px;">{op.get("departamento","")}</span>
                <span style="background:#EAF3DE;color:#27500A;font-size:11px;padding:2px 8px;
                             border-radius:99px;">{op.get("modalidad","")}</span>
                <span style="background:#FAEEDA;color:#633806;font-size:11px;padding:2px 8px;
                             border-radius:99px;">{op.get("estado","")}</span>
              </div>
            </div>
            <div style="text-align:right;min-width:80px;margin-left:16px;">
              <div style="background:{s_bg};color:{s_color};border-radius:8px;padding:8px 12px;">
                <div style="font-size:22px;font-weight:700;line-height:1;">{score}</div>
                <div style="font-size:10px;margin-top:2px;">{s_label}</div>
              </div>
            </div>
          </div>
          <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:12px;">
            <tr>
              <td style="color:#888780;padding:3px 0;width:45%;">Proceso N°</td>
              <td style="color:#2c2c2a;font-weight:500;">{op.get("id","—")}</td>
            </tr>
            <tr>
              <td style="color:#888780;padding:3px 0;">Cuantía estimada</td>
              <td style="color:#185FA5;font-weight:500;">{op.get("cuantia","No especificado")}</td>
            </tr>
            <tr>
              <td style="color:#888780;padding:3px 0;">Publicación</td>
              <td style="color:#2c2c2a;font-weight:500;">{op.get("fecha_publicacion","—")}</td>
            </tr>
            <tr>
              <td style="color:#888780;padding:3px 0;">Cierre</td>
              <td style="color:#2c2c2a;font-weight:500;">{op.get("fecha_cierre","—")}</td>
            </tr>
          </table>
          <div style="background:#f5f4ef;border-radius:6px;padding:10px 12px;
                      font-size:12px;color:#5F5E5A;margin-bottom:12px;line-height:1.6;">
            <strong style="color:#2c2c2a;">Análisis del agente:</strong>
            {op.get("razonamiento","Sin análisis disponible.")}
          </div>
          <a href="{url}" style="display:inline-block;background:#185FA5;color:#ffffff;
                                  text-decoration:none;font-size:13px;font-weight:500;
                                  padding:8px 16px;border-radius:6px;">
            Ver en SECOP II →
          </a>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f5f4ef;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
  <div style="max-width:620px;margin:24px auto;padding:0 16px;">
    <div style="background:#0C447C;border-radius:10px 10px 0 0;padding:20px 24px;">
      <div style="color:#E6F1FB;font-size:18px;font-weight:600;">
        SECOP II — Alertas de Oportunidad
      </div>
      <div style="color:#85B7EB;font-size:13px;margin-top:4px;">
        {datetime.now().strftime("%d de %B de %Y — %H:%M")} · {len(oportunidades)} oportunidad{"es" if len(oportunidades) != 1 else ""} nueva{"s" if len(oportunidades) != 1 else ""}
      </div>
    </div>
    <div style="background:#faf9f5;padding:20px;border:1px solid #e0dfd7;border-top:none;border-radius:0 0 10px 10px;">
      {cards_html}
      <div style="text-align:center;margin-top:16px;font-size:11px;color:#888780;">
        Este correo fue generado automáticamente por el Agente SECOP II.<br>
        Configurado en GitHub Actions · Colombia
      </div>
    </div>
  </div>
</body>
</html>"""


def send_email_alert(oportunidades: list[dict]):
    """Envía las oportunidades por correo SMTP."""
    if not oportunidades:
        return

    host  = os.getenv("SMTP_HOST", "")
    port  = int(os.getenv("SMTP_PORT", "587"))
    user  = os.getenv("SMTP_USER", "")
    pwd   = os.getenv("SMTP_PASS", "")
    from_ = os.getenv("SMTP_FROM", user)
    to    = os.getenv("SMTP_TO", "")

    if not all([host, user, pwd, to]):
        log.warning("Config SMTP incompleta. Omitiendo envío de correo.")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"🔔 SECOP II — {len(oportunidades)} nueva{'s' if len(oportunidades)!=1 else ''} oportunidad{'es' if len(oportunidades)!=1 else ''}"
    msg["From"]    = from_
    msg["To"]      = to

    # Texto plano (fallback)
    plain = f"SECOP II — {len(oportunidades)} oportunidades nuevas\n\n"
    for op in oportunidades:
        plain += f"• {op.get('entidad')} | {op.get('objeto','')[:80]}\n"
        plain += f"  Score: {op.get('score')} | {op.get('cuantia','')}\n"
        plain += f"  {op.get('url','')}\n\n"

    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(_build_html(oportunidades), "html", "utf-8"))

    try:
        with smtplib.SMTP(host, port) as server:
            server.ehlo()
            server.starttls()
            server.login(user, pwd)
            server.sendmail(from_, to.split(","), msg.as_string())
        log.info(f"Correo de alerta enviado a {to}")
    except Exception as e:
        log.error(f"Error enviando correo: {e}")


# ── Telegram ──────────────────────────────────────────────────────────────────
def send_telegram_alert(oportunidades: list[dict]):
    """Envía un resumen por Telegram Bot."""
    token   = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    if not token or not chat_id:
        log.info("Telegram no configurado. Omitiendo.")
        return

    if not oportunidades:
        return

    lines = [f"🔔 *SECOP II — {len(oportunidades)} oportunidad{'es' if len(oportunidades)!=1 else ''} nueva{'s' if len(oportunidades)!=1 else ''}*\n"]
    for i, op in enumerate(oportunidades[:5], 1):  # máx 5 en Telegram
        score = op.get("score", 0)
        emoji = "🟢" if score >= 75 else "🟡" if score >= 55 else "⚪"
        lines.append(
            f"{emoji} *{op.get('entidad','?')}*\n"
            f"_{op.get('objeto','')[:100]}_\n"
            f"Score: {score} | {op.get('cuantia','?')}\n"
            f"Cierre: {op.get('fecha_cierre','?')}"
        )

    if len(oportunidades) > 5:
        lines.append(f"\n_...y {len(oportunidades)-5} más. Ver correo para detalle completo._")

    text = "\n\n".join(lines)
    url  = f"https://api.telegram.org/bot{token}/sendMessage"
    data = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
    }).encode()

    try:
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                log.info("Alerta enviada por Telegram.")
            else:
                log.error(f"Telegram API error: {result}")
    except Exception as e:
        log.error(f"Error enviando Telegram: {e}")


# ── CLI para notificación de errores ─────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["error", "test"], default="test")
    parser.add_argument("--message", default="Test del agente SECOP II")
    args = parser.parse_args()

    if args.mode == "error":
        # Notificación de fallo del workflow
        to   = os.getenv("SMTP_TO", "")
        host = os.getenv("SMTP_HOST", "")
        user = os.getenv("SMTP_USER", "")
        pwd  = os.getenv("SMTP_PASS", "")
        port = int(os.getenv("SMTP_PORT", "587"))
        if all([host, user, pwd, to]):
            msg = MIMEText(args.message, "plain", "utf-8")
            msg["Subject"] = "❌ SECOP II Agent — Error en ejecución"
            msg["From"]    = user
            msg["To"]      = to
            with smtplib.SMTP(host, port) as s:
                s.starttls(); s.login(user, pwd)
                s.sendmail(user, to.split(","), msg.as_string())
    elif args.mode == "test":
        test_op = [{
            "id": "TEST-001", "entidad": "MinTIC Colombia",
            "objeto": "Prueba del sistema de alertas SECOP II",
            "departamento": "Bogotá D.C.", "modalidad": "Licitación Pública",
            "estado": "Publicado", "cuantia": "COP 500.000.000",
            "fecha_publicacion": datetime.now().strftime("%Y-%m-%d"),
            "fecha_cierre": "2025-12-31", "score": 85,
            "razonamiento": "Este es un proceso de prueba para validar el sistema.",
            "url": "https://community.secop.gov.co",
        }]
        send_email_alert(test_op)
        send_telegram_alert(test_op)
