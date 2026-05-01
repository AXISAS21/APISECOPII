# SECOP II — Agente de Oportunidades en GitHub Actions

Agente de scraping automatizado que monitorea el portal SECOP II de Colombia,
identifica oportunidades de licitación relevantes para tu empresa y envía alertas
por correo y/o Telegram.

---

## Estructura del proyecto

```
secop-agent/
├── .github/
│   └── workflows/
│       └── secop-agent.yml     ← Workflow principal (schedule + ejecución)
├── src/
│   ├── agent.py                ← Scraper Playwright + análisis Claude
│   ├── state_manager.py        ← Persistencia de estado en GitHub Gist
│   └── notify.py               ← Alertas por Email y Telegram
├── state/                      ← Generado en runtime (no versionar)
├── requirements.txt
└── README.md
```

---

## Configuración paso a paso

### 1. Crear el repositorio en GitHub

- Crear un repositorio **privado** en GitHub (obligatorio — contiene credenciales)
- Clonar localmente y copiar todos los archivos de este proyecto
- Hacer push del código inicial

### 2. Configurar los GitHub Secrets

En tu repositorio → Settings → Secrets and variables → Actions → New repository secret:

#### Secrets obligatorios

| Secret | Descripción | Ejemplo |
|--------|-------------|---------|
| `ANTHROPIC_API_KEY` | API key de Anthropic (Claude) | `sk-ant-...` |
| `SECOP_SECTOR` | Sector de interés | `Servicios Financieros` |
| `SECOP_ZONAS` | Zonas separadas por coma | `Bogotá D.C.,Santander,Antioquia` |
| `SECOP_KEYWORDS` | Palabras clave del negocio | `fiducia, recaudo, tesorería` |
| `SMTP_HOST` | Servidor de correo saliente | `smtp.gmail.com` |
| `SMTP_PORT` | Puerto SMTP | `587` |
| `SMTP_USER` | Usuario/correo SMTP | `miempresa@gmail.com` |
| `SMTP_PASS` | Contraseña de aplicación | `xxxx xxxx xxxx xxxx` |
| `SMTP_TO` | Correo(s) destinatario(s) | `director@empresa.com` |

#### Secrets opcionales pero recomendados

| Secret | Descripción | Valor por defecto |
|--------|-------------|-------------------|
| `GIST_TOKEN` | Token GitHub con scope `gist` (para persistir estado) | — |
| `GIST_ID` | ID del Gist (se obtiene en la primera ejecución) | — |
| `SECOP_SCORE_MIN` | Score mínimo para incluir una oportunidad | `55` |
| `SECOP_MODALIDAD` | Filtrar por modalidad específica | (todas) |
| `SECOP_CUANTIA_MIN` | Cuantía mínima en pesos | `0` |
| `SMTP_FROM` | Remitente del correo | igual a SMTP_USER |
| `TELEGRAM_BOT_TOKEN` | Token del bot de Telegram | — |
| `TELEGRAM_CHAT_ID` | Chat ID para recibir alertas | — |

### 3. Configurar el GIST_TOKEN (estado persistente)

El agente usa un GitHub Gist privado para recordar qué procesos ya notificó
y evitar duplicados entre ejecuciones.

1. Ir a github.com → Settings → Developer settings → Personal access tokens → Fine-grained tokens
2. Crear token con permiso: **Gists → Read and write**
3. Guardar el token como secret `GIST_TOKEN`
4. En la primera ejecución, el agente creará el Gist automáticamente y
   mostrará el ID en los logs → guardar ese ID como secret `GIST_ID`

### 4. Configurar Gmail para SMTP (si usas Gmail)

1. Activar verificación en dos pasos en tu cuenta Google
2. Ir a: Cuenta Google → Seguridad → Contraseñas de aplicaciones
3. Crear una contraseña de aplicación para "Correo"
4. Usar esa contraseña de 16 caracteres como `SMTP_PASS`
5. `SMTP_HOST` = `smtp.gmail.com`, `SMTP_PORT` = `587`

### 5. Configurar Telegram (opcional)

1. Hablar con @BotFather en Telegram → `/newbot` → obtener token
2. Enviar un mensaje a tu bot y luego acceder a:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   para obtener el `chat_id`
3. Guardar ambos como secrets

### 6. Primera ejecución manual

En tu repositorio → Actions → SECOP II Agente → Run workflow

Revisa los logs para verificar que:
- El scraping llegó al portal SECOP II
- Claude procesó y puntuó los resultados
- Se envió el correo de alerta
- El Gist se creó con el estado inicial

---

## Horario de ejecución

El workflow corre 4 veces al día en horario Colombia (UTC-5):

```yaml
- cron: "0 12,17,22,3 * * *"
```

| Cron UTC | Hora Colombia |
|----------|---------------|
| 03:00 UTC | 10:00 PM |
| 12:00 UTC | 7:00 AM  |
| 17:00 UTC | 12:00 PM |
| 22:00 UTC | 5:00 PM  |

Para cambiar la frecuencia, editar el archivo `secop-agent.yml` línea del `cron`.
Referencia: https://crontab.guru

---

## Ejecución manual con parámetros

Desde Actions → Run workflow, puedes pasar:
- **sector**: sobrescribe el sector configurado en secrets
- **zona**: sobrescribe las zonas (ej: `Antioquia,Bogotá D.C.`)
- **force_notify**: envía alerta aunque no haya oportunidades nuevas

---

## Límites del plan gratuito de GitHub Actions

| Recurso | Límite free |
|---------|-------------|
| Minutos/mes | 2,000 min |
| Almacenamiento artefactos | 500 MB |
| Retención artefactos | 90 días (configurado a 30) |

Con 4 ejecuciones/día × ~5 min c/u = 600 min/mes.
Uso estimado: **30% del límite gratuito**. Margen amplio.

---

## Solución de problemas comunes

**El scraping no extrae procesos:**
SECOP II puede cambiar su estructura HTML. Revisar los logs del workflow
en Actions → la ejecución fallida → logs del paso "Ejecutar agente".
Puede requerir actualizar los selectores CSS en `agent.py`.

**El correo no llega:**
Verificar que `SMTP_PASS` sea una contraseña de aplicación (no la contraseña
normal de Gmail). Revisar que `SMTP_TO` esté escrito correctamente.

**El estado no persiste entre ejecuciones:**
Verificar que `GIST_TOKEN` tiene permisos de escritura en Gists y que
`GIST_ID` está configurado después de la primera ejecución.

**Rate limit de Claude API:**
Si hay muchos procesos, el análisis puede tardar. El script procesa en
lotes de 5 con pausa de 1 segundo entre llamadas.
