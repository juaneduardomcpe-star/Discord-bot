# ==============================================
# BOT Academia Calistenia - Versión final
# Funciones:
# - !setup: crea la plantilla de canales y roles básicos
# - Sistema de XP y niveles (hasta nivel 200) con roles automáticos y nombres motivadores
# - Canal #level-up para anuncios de subida de nivel
# - Mensaje de bienvenida en #bienvenida (on_member_join)
# - Programación de clases: !clase_gratis, !clase_premium, !clases
# - Recordatorios de clases (@everyone): 2 días, 1 día y el mismo día (a las 9:00)
# - Recordatorio de asesorías cada 2 días en #asesorias-personales
# - Ranking semanal (Top 10) publicado en #ranking cada domingo; rol acumulable de Campeón de la Semana #N
# - Envío de DM a Top 10 si el servidor tiene más de 15 miembros
# - Comandos !help (usuarios) y !adminhelp (admins)
#
# Instrucciones: ejecutar con Python 3.10+ y discord.py instalado.
# Asegúrate de activar en el Developer Portal: MESSAGE CONTENT INTENT, SERVER MEMBERS INTENT, PRESENCE INTENT
# Guarda este archivo como setup_discord_server.py y ejecútalo con: python setup_discord_server.py
# Luego en tu servidor usa: !setup
# ==============================================

import discord
from discord.ext import commands, tasks
import json
import os
from datetime import datetime, timedelta

INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True
INTENTS.presences = True
bot = commands.Bot(command_prefix="!", intents=INTENTS, help_command=None)

# Archivos de datos
XP_FILE = "xp_data.json"
CLASES_FILE = "clases.json"

# Datos en memoria
xp_data = {}        # estructura: {user_id: {"xp": int, "level": int, "weekly_xp": int}}

# --- Daily XP limit tracking ---
from collections import defaultdict
from datetime import datetime, timedelta

daily_counters = defaultdict(lambda: {"routine_done": 0, "media": 0, "last_reset": datetime.utcnow().date()})
last_activity = {}  # track last activity per user id

def reset_daily_counters():
    today = datetime.utcnow().date()
    for user_id, counters in daily_counters.items():
        if counters["last_reset"] != today:
            counters["routine_done"] = 0
            counters["media"] = 0
            counters["last_reset"] = today

clases_data = {"gratis": [], "premium": []}  # guarda ISO datetimes

# Configuración de XP y niveles
XP_PER_MESSAGE = 5
XP_RUTINA_HECHA = 15
XP_ATTACHMENT = 20

# Títulos base cada 10 niveles (hasta 200)
TITLES_BASE = {
    10: "ESPARTANO ⚔️",
    20: "GUERRERO 🔥",
    30: "TITÁN 💪",
    40: "LEYENDA 🏆",
    50: "DIOS DE LA BARRA 🌌",
    60: "JAGUAR ÁGIL 🐆",
    70: "FÉNIX RENACIDO 🔥🦅",
    80: "CAMPEÓN DEL HIERRO 🏋️‍♂️",
    90: "BESTIA INDOMABLE 🐺",
    100: "MAESTRO ABSOLUTO 👑",
    110: "GLADIADOR LEGENDARIO ⚔️",
    120: "HÉROE ETERNO ✨",
    130: "CAMPEÓN CELESTIAL 🌠",
    140: "SEÑOR DE LA FORTALEZA 🏰",
    150: "SACERDOTE DEL MOVIMIENTO 🔮",
    160: "VALIENTE IMPERECEDERO 🛡️",
    170: "DOMINADOR DEL CUERPO 🔱",
    180: "FORJADOR DE MITOS 🔥",
    190: "ARQUETIPO DE LA FUERZA ⚡",
    200: "LEYENDA SUPREMA ⚡"
}

# Paleta de colores rotativa (discord.Color)
COLOR_PALETTE = [
    discord.Color.blue(),
    discord.Color.purple(),
    discord.Color.orange(),
    discord.Color.teal(),
    discord.Color.green(),
    discord.Color.gold(),
    discord.Color.dark_blue(),
    discord.Color.magenta(),
    discord.Color.dark_gold(),
    discord.Color.dark_green(),
]

# Utilidades de almacenamiento
def load_json(filename, default):
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def load_all():
    global xp_data, clases_data
    xp_data = load_json(XP_FILE, {})
    clases_data = load_json(CLASES_FILE, {"gratis": [], "premium": []})

def save_all():
    save_json(XP_FILE, xp_data)
    save_json(CLASES_FILE, clases_data)

# Niveles: cálculo simple
def get_level(xp: int):
    level = 0
    while xp >= (level + 1) * 50 and level < 10000:
        level += 1
    return level

# Función para obtener título y nombre de rol para un nivel específico
def get_title_for_level(level: int):
    if level < 1:
        return None
    if level < 10:
        return "Rookie 🐣"
    # Si es múltiplo de 10 y está en TITLES_BASE
    ten = (level // 10) * 10
    base_title = TITLES_BASE.get(ten)
    if not base_title:
        # fallback genérico
        base_title = f"NIVEL {ten}"
    # Si level es exactamente el múltiplo de 10 -> título base
    if level % 10 == 0:
        return base_title
    # Si level es múltiplo de 5 (ej. 15, 25) -> variante especial
    if level % 5 == 0:
        return f"{base_title} DISCIPLINADO"
    # Intermedios -> añadir adjetivo rotativo
    extras = ["CALISTÉNICO", "INCANSABLE", "INDOMABLE", "DE HIERRO", "PODEROSO", "EN ASCENSO"]
    adj = extras[(level % len(extras)) - 1]
    return f"{base_title} {adj}"

# Crear/obtener rol por nombre con color opcional
async def ensure_role(guild: discord.Guild, name: str, color: discord.Color = None, mentionable: bool = False):
    role = discord.utils.get(guild.roles, name=name)
    if role:
        return role
    try:
        role = await guild.create_role(name=name, color=color or discord.Color.default(), mentionable=mentionable)
        return role
    except Exception as e:
        print("Error creando rol:", e)
        return None

# Asignar roles de nivel (se crea rol por nivel alcanzado)
async def assign_level_role(member: discord.Member, new_level: int):
    # Solo hacemos roles visibles para niveles >=1
    if new_level < 1:
        return
    guild = member.guild
    role_name = get_title_for_level(new_level)
    # color pick based on level to rotate
    color = COLOR_PALETTE[(new_level // 5) % len(COLOR_PALETTE)]
    role = await ensure_role(guild, role_name, color=color, mentionable=False)
    if not role:
        return
    # Remover roles de niveles previos asignados por el bot (si coinciden con alguno de nuestras naming)
    for r in guild.roles:
        if r.name == role_name:
            continue
        # If role name matches any generated title, remove it
        # to keep only the latest level role, we remove previous generated roles present in member
        # We'll consider our generated titles as those present in TITLES_BASE values or containing base words
        for ten_title in TITLES_BASE.values():
            if ten_title in r.name or "Rookie" in r.name:
                if r in member.roles:
                    try:
                        await member.remove_roles(r)
                    except Exception:
                        pass
    # Add new role
    try:
        await member.add_roles(role)
    except Exception as e:
        print("No se pudo añadir rol:", e)
    # Announce in #level-up if channel exists
    level_up_channel = discord.utils.get(guild.text_channels, name="level-up")
    if level_up_channel:
        try:
            await level_up_channel.send(f"🎉 Enhorabuena {member.mention}, has subido a **nivel {new_level}** — **{role_name}**. ¡Sigue trabajando, crack! 💪")
        except Exception:
            pass
    # DM friendly congratulation
    try:
        await member.send(f"🎉 ¡Felicidades! Subiste a nivel {new_level} — {role_name}. Sigue así 💪")
    except Exception:
        pass

# Eventos de mensajes para XP
@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return
    # procesar comandos primero
    await bot.process_commands(message)
    # luego manejar XP
    user_id = str(message.author.id)
    if user_id not in xp_data:
        xp_data[user_id] = {"xp": 0, "level": 0, "weekly_xp": 0}
    gained = XP_PER_MESSAGE
    if "RUTINA HECHA!" in (message.content or "").upper():
        gained += XP_RUTINA_HECHA
    if message.attachments:
        gained += XP_ATTACHMENT
    xp_data[user_id]["xp"] += gained
    xp_data[user_id]["weekly_xp"] = xp_data[user_id].get("weekly_xp", 0) + gained
    old_level = xp_data[user_id].get("level", 0)
    new_level = get_level(xp_data[user_id]["xp"])
    if new_level > old_level:
        xp_data[user_id]["level"] = new_level
        # assign role and announce
        await assign_level_role(message.author, new_level)
    save_all()

# Comando para ver nivel
@bot.command(name="nivel")
async def cmd_nivel(ctx):
    user_id = str(ctx.author.id)
    if user_id not in xp_data:
        await ctx.send("Aún no tienes XP. ¡Empieza a participar!")
        return
    xp = xp_data[user_id]["xp"]
    lvl = xp_data[user_id]["level"]
    await ctx.send(f"📊 {ctx.author.mention} eres nivel **{lvl}** con {xp} XP.")

# Comandos de clases
def parse_datetime(fecha: str, hora: str):
    try:
        dt = datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M")
        return dt
    except Exception:
        return None

@bot.command(name="clase_gratis")
@commands.has_permissions(administrator=True)
async def cmd_clase_gratis(ctx, fecha: str, hora: str):
    dt = parse_datetime(fecha, hora)
    if not dt:
        await ctx.send("❌ Formato inválido. Usa: !clase_gratis YYYY-MM-DD HH:MM")
        return
    clases_data["gratis"].append(dt.isoformat())
    save_all()
    await ctx.send(f"✅ Clase gratuita programada para {dt.strftime('%d/%m/%Y %H:%M')}")

@bot.command(name="clase_premium")
@commands.has_permissions(administrator=True)
async def cmd_clase_premium(ctx, fecha: str, hora: str):
    dt = parse_datetime(fecha, hora)
    if not dt:
        await ctx.send("❌ Formato inválido. Usa: !clase_premium YYYY-MM-DD HH:MM")
        return
    clases_data["premium"].append(dt.isoformat())
    save_all()
    await ctx.send(f"✅ Clase premium programada para {dt.strftime('%d/%m/%Y %H:%M')}")

@bot.command(name="clases")
async def cmd_clases(ctx):
    load_all()
    msg_lines = []
    if not clases_data["gratis"] and not clases_data["premium"]:
        await ctx.send("📅 No hay clases programadas.")
        return
    if clases_data["gratis"]:
        msg_lines.append("**Gratis:**")
        for c in clases_data["gratis"]:
            dt = datetime.fromisoformat(c)
            msg_lines.append(f" - {dt.strftime('%d/%m/%Y %H:%M')}")
    if clases_data["premium"]:
        msg_lines.append("\n**Premium:**")
        for c in clases_data["premium"]:
            dt = datetime.fromisoformat(c)
            msg_lines.append(f" - {dt.strftime('%d/%m/%Y %H:%M')}")
    await ctx.send("📅 **Clases programadas:**\n" + "\n".join(msg_lines))

# Task: revisar clases cada hora y mandar recordatorios a las 9:00
@tasks.loop(minutes=30)
async def revisar_clases():
    now = datetime.now()
    load_all()
    # solo enviar recordatorios a las 9:00 hora del sistema
    current_hour = now.hour
    if current_hour != 9:
        return
    for tipo, lista in clases_data.items():
        canal_name = "clases-grupales" if tipo == "gratis" else "clases-exclusivas"
        for c in list(lista):  # lista copia para evitar modificación durante iteración
            try:
                dt = datetime.fromisoformat(c)
            except Exception:
                continue
            dias = (dt.date() - now.date()).days
            if dias in [2,1,0]:
                canal = discord.utils.get(bot.get_all_channels(), name=canal_name)
                if not canal:
                    continue
                if tipo == "gratis":
                    await canal.send(f"@everyone 🚨 ¡Recordatorio!\nClase gratuita en {dias} día(s).\n📅 {dt.strftime('%d/%m/%Y %H:%M')}\n💪 ¡No faltes!")
                else:
                    await canal.send(f"@everyone 🔒 ¡Recordatorio!\nClase premium en {dias} día(s).\n📅 {dt.strftime('%d/%m/%Y %H:%M')}\n🔥 Nos vemos en el canal premium.")

# Task: Recordatorio de asesorías cada 48 horas
@tasks.loop(hours=48)
async def recordatorio_asesorias():
    canal = discord.utils.get(bot.get_all_channels(), name="asesorias-personales")
    if canal:
        await canal.send("@everyone 📢 ¿Ya reservaste tu asesoría 1 a 1 Premium?\nNo te pierdas la oportunidad de progresar con guía personalizada 💪")

# Ranking semanal: se ejecuta una vez al día y publica el domingo (weekday==6)
@tasks.loop(hours=24)
async def ranking_semanal():
    now = datetime.now()
    # comprobar domingo a las 10:00 para publicar ranking
    if now.weekday() != 6 or now.hour != 10:
        return
    load_all()
    # recopilar weekly_xp
    leaderboard = []
    for user_id, info in xp_data.items():
        weekly = info.get("weekly_xp", 0)
        leaderboard.append((user_id, weekly))
    # ordenar desc
    leaderboard.sort(key=lambda x: x[1], reverse=True)
    top10 = leaderboard[:10]
    # publicar en #ranking
    ranking_channel = discord.utils.get(bot.get_all_channels(), name="ranking")
    if ranking_channel:
        lines = ["📊 **TOP 10 de la semana:**"]
        for i, (user_id, weekly) in enumerate(top10, start=1):
            member = bot.get_user(int(user_id))
            mention = f"<@{user_id}>" if member is None else member.mention
            lines.append(f"{i}. {mention} — {weekly} XP")
        await ranking_channel.send("\n".join(lines))
    # Campeón y rol acumulable
    if top10:
        champion_user_id = top10[0][0]
        guilds = bot.guilds
        # Para cada guild donde tengamos al campeón, asignarle rol de campeón con número incremental
        for guild in guilds:
            member = guild.get_member(int(champion_user_id))
            if not member:
                continue
            # calcular siguiente N para el rol
            max_n = 0
            for r in guild.roles:
                if r.name.startswith("🏆 Campeón de la Semana #"):
                    try:
                        n = int(r.name.split("#")[-1])
                        if n > max_n:
                            max_n = n
                    except:
                        pass
            next_n = max_n + 1
            role_name = f"🏆 Campeón de la Semana #{next_n}"
            color = discord.Color.gold()
            role = await ensure_role(guild, role_name, color=color, mentionable=False)
            try:
                await member.add_roles(role)
            except Exception:
                pass
            # anunciar en ranking_channel del guild (si existe)
            guild_ranking_channel = discord.utils.get(guild.text_channels, name="ranking")
            if guild_ranking_channel:
                await guild_ranking_channel.send(f"🏆 ¡Enhorabuena {member.mention}! Has sido el **Campeón de la Semana #{next_n}**. ¡Sigue así!")
    # Envío de DM al top10 si el servidor tiene >15 miembros
    for guild in bot.guilds:
        if guild.member_count <= 15:
            continue
        for user_id, weekly in top10:
            member = guild.get_member(int(user_id))
            if not member:
                continue
            try:
                await member.send(f"🚀 Felicitaciones {member.display_name}! Estás en el TOP 10 de la Academia de Calistenia esta semana con {weekly} XP. ¡Sigue compartiendo tus progresos!")
            except Exception:
                pass
    # resetear weekly_xp
    for user_id in xp_data.keys():
        xp_data[user_id]["weekly_xp"] = 0
    save_all()

# Comandos de ayuda

@bot.command(name="help")
async def cmd_help(ctx):
    msg = """**Comandos (Miembros):**
`!nivel` - Muestra tu nivel y XP.
`!clases` - Muestra próximas clases programadas.
`!reto` - Ver el reto semanal (si está activo).

Gana XP comentando, compartiendo progresos (fotos/videos) y escribiendo `RUTINA HECHA!` para bonus.
Subirás de nivel y recibirás roles motivadores.
"""
    await ctx.send(msg)


@bot.command(name="adminhelp")
@commands.has_permissions(administrator=True)
async def cmd_adminhelp(ctx):
    msg = (
        "**Comandos (Administradores):**\n"
        "`!setup` - Crea o repara la estructura del servidor (canales/roles básicos).\n"
        "`!clase_gratis YYYY-MM-DD HH:MM` - Programa clase gratuita.\n"
        "`!clase_premium YYYY-MM-DD HH:MM` - Programa clase premium.\n"
        "`!clases` - Lista clases programadas.\n"
        "`!nivel` - Ver nivel del autor (uso general).\n"
        "`!bienvenida @usuario` - (Admin) Envía mensaje de bienvenida de prueba para el usuario mencionado.\n\n"
        "Notas de administración:\n- Activa los Intents en el Developer Portal (Message Content, Server Members, Presences).\n- Mantén al bot corriendo para que tareas programadas funcionen.\n"
    )
    await ctx.send(msg)

@bot.command(name="bienvenida")
@commands.has_permissions(administrator=True)
async def cmd_bienvenida(ctx, member: discord.Member):
    channel = discord.utils.get(ctx.guild.text_channels, name="bienvenida")
    if not channel:
        await ctx.send("No existe el canal #bienvenida. Usa !setup para crearlo.")
        return
    try:
        await channel.send(
            f"👋 Bienvenido {member.mention} a la Academia de Calistenia 🏋️\n"
            "Aquí entrenamos juntos, compartimos progresos y nos respetamos siempre 💪🔥\n"
            "📌 No olvides leer #reglas\n"
            "📸 Comparte tus avances en #progresos y motiva a la comunidad\n"
            "¡Prepárate para crecer con nosotros!"
        )
        await ctx.send("Mensaje de bienvenida enviado.")
    except Exception as e:
        await ctx.send(f"No se pudo enviar el mensaje: {e}")

# Evento: bienvenida automática cuando un miembro se une
@bot.event
async def on_member_join(member):
    guild = member.guild
    channel = discord.utils.get(guild.text_channels, name="bienvenida")
    if channel:
        try:
            await channel.send(
                f"👋 Bienvenido {member.mention} a la Academia de Calistenia 🏋️\n"
                "Aquí entrenamos juntos, compartimos progresos y nos respetamos siempre 💪🔥\n"
                "📌 No olvides leer #reglas\n"
                "📸 Comparte tus avances en #progresos y motiva a la comunidad\n"
                "¡Prepárate para crecer con nosotros!"
            )
        except Exception:
            pass

# Setup del servidor
@bot.command(name="setup")
@commands.has_permissions(administrator=True)
async def cmd_setup(ctx):
    guild = ctx.guild
    # Categorías y canales base
    categorias = {
        "📜 Información": ["bienvenida", "reglas", "anuncios", "clases-grupales"],
        "🏋️ Entrenamiento gratuito": ["rutina-semanal", "videos-explicativos"],
        "💬 Comunidad": ["presentaciones", "charla-general", "progresos"],
        "🎥 Clases en vivo": [],
        "💎 Premium": ["asesorias-personales", "clases-exclusivas"],
        "🏅 Comunidad & Gamificación": ["ranking", "level-up"]
    }
    for cat, chans in categorias.items():
        category = discord.utils.get(guild.categories, name=cat)
        if not category:
            category = await guild.create_category(cat)
        for ch in chans:
            if not discord.utils.get(category.channels, name=ch):
                await guild.create_text_channel(ch, category=category)
    # Voice channel
    if not discord.utils.get(guild.voice_channels, name="Clases en directo"):
        await guild.create_voice_channel("Clases en directo")
    await ctx.send("✅ Servidor configurado con plantilla completa.")

# Eventos on_ready
@bot.event
async def on_ready():
    load_all()
    # iniciar tasks
    revisar_clases.start()
    recordatorio_asesorias.start()
    ranking_semanal.start()
    check_inactivity.start()
    print(f"✅ Bot conectado como {bot.user} - Servidores: {[g.name for g in bot.guilds]}")

# Run

@bot.command(name="test_xp")
@commands.has_permissions(administrator=True)
async def cmd_test_xp(ctx, member: discord.Member, cantidad: int):
    """
    Añade XP de prueba a un usuario para test de niveles y ranking.
    Uso: !test_xp @usuario 500
    """
    user_id = str(member.id)
    if user_id not in xp_data:
        xp_data[user_id] = {"xp": 0, "level": 0, "weekly_xp": 0}

    xp_data[user_id]["xp"] += cantidad
    xp_data[user_id]["weekly_xp"] = xp_data[user_id].get("weekly_xp", 0) + cantidad
    old_level = xp_data[user_id].get("level", 0)
    new_level = get_level(xp_data[user_id]["xp"])
    xp_data[user_id]["level"] = new_level
    save_all()

    await ctx.send(f"✅ {member.mention} ha recibido {cantidad} XP de prueba. (Total XP: {xp_data[user_id]['xp']})")
    if new_level > old_level:
        await assign_level_role(member, new_level)

    # --- Generate a quick weekly ranking for THIS GUILD only (test mode) ---
    leaderboard = []
    for uid, info in xp_data.items():
        weekly = info.get("weekly_xp", 0)
        leaderboard.append((uid, weekly))
    leaderboard.sort(key=lambda x: x[1], reverse=True)
    top10 = leaderboard[:10]

    ranking_channel = discord.utils.get(ctx.guild.text_channels, name="ranking")
    if ranking_channel:
        lines = ["📊 **TOP 10 de la semana (Test):**"]
        for i, (uid, weekly) in enumerate(top10, start=1):
            mention = f"<@{uid}>"
            lines.append(f"{i}. {mention} — {weekly} XP")
        await ranking_channel.send("\n".join(lines))

    # Assign champion role for this guild if exists in top10
    if top10:
        champion_user_id = top10[0][0]
        member_obj = ctx.guild.get_member(int(champion_user_id))
        if member_obj:
            max_n = 0
            for r in ctx.guild.roles:
                if r.name.startswith("🏆 Campeón de la Semana #"):
                    try:
                        n = int(r.name.split("#")[-1])
                        if n > max_n:
                            max_n = n
                    except:
                        pass
            next_n = max_n + 1
            role_name = f"🏆 Campeón de la Semana #{next_n}"
            color = discord.Color.gold()
            role = await ensure_role(ctx.guild, role_name, color=color, mentionable=False)
            try:
                await member_obj.add_roles(role)
            except Exception:
                pass
            if ranking_channel:
                await ranking_channel.send(f"🏆 ¡Enhorabuena {member_obj.mention}! Has sido el **Campeón de la Semana #{next_n}**. (Test)")

    # Send DMs to top10 if guild has > 15 members
    if ctx.guild.member_count > 15:
        for uid, weekly in top10:
            m = ctx.guild.get_member(int(uid))
            if not m:
                continue
            try:
                await m.send(f"🚀 Felicitaciones {m.display_name}! Estás en el TOP 10 de la Academia de Calistenia esta semana con {weekly} XP. ¡Sigue compartiendo tus progresos! (Mensaje de prueba)")
            except Exception:
                pass


if __name__ == "__main__":
    load_all()
    TOKEN = os.getenv("DISCORD_BOT_TOKEN") or input("Pega tu DISCORD_BOT_TOKEN: ").strip()
    
@tasks.loop(hours=24)
async def check_inactivity():
    now = datetime.utcnow()
    for guild in bot.guilds:
        for member in guild.members:
            if member.bot:
                continue
            uid = str(member.id)
            last = last_activity.get(uid)
            if not last:
                continue
            if (now - last).days >= 7:
                try:
                    await member.send("💪 ¡Hey {0.display_name}!\nNotamos que llevas unos días sin pasar por la Academia de Calistenia 🏋️‍♂️.\n¡Vuelve a entrenar con nosotros, comparte tu progreso y recuerda que puedes preguntar lo que necesites en la comunidad!\n🔥 ¡Aquí nadie se queda atrás!".format(member))
                    # Reset activity so they won't get spammed
                    last_activity[uid] = now
                except Exception:
                    pass

@check_inactivity.before_loop
async def before_check_inactivity():
    await bot.wait_until_ready()
bot.run(TOKEN)
