import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timedelta
import asyncio
import json
import os
import re

# ============================================
# CONFIGURATION
# ============================================
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = 1382014351187382332
REVIEW_CHANNEL_ID = 1453787171625373729

# Couleurs
COLOR_SUCCESS = 0x00FF00
COLOR_ERROR = 0xFF0000
COLOR_INFO = 0x3498DB
COLOR_WARNING = 0xFFA500
COLOR_REVIEW = 0x2F3136

# Fichiers JSON
BLACKLIST_FILE = "blacklist.json"
WHITELIST_FILE = "whitelist.json"
TEMPBANS_FILE = "tempbans.json"
WARNINGS_FILE = "warnings.json"

# ============================================
# FONCTIONS JSON
# ============================================
def load_json(filename):
    if os.path.exists(filename):
        with open(filename, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_json(filename, data):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

# ============================================
# FONCTIONS EMBED
# ============================================
def create_embed(title, description, color=COLOR_INFO, footer_text="Mod Bot • Système de Modération"):
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.utcnow()
    )
    embed.set_footer(text=footer_text)
    return embed

# ============================================
# INITIALISATION DU BOT
# ============================================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ============================================
# CHARGEMENT DES DONNÉES
# ============================================
blacklist = load_json(BLACKLIST_FILE)
whitelist = load_json(WHITELIST_FILE)
tempbans = load_json(TEMPBANS_FILE)
warnings = load_json(WARNINGS_FILE)

# ============================================
# UTILITAIRES
# ============================================
def is_blacklisted(user_id: int) -> bool:
    return str(user_id) in blacklist

def is_whitelisted(user_id: int) -> bool:
    return str(user_id) in whitelist

async def check_blacklist(interaction: discord.Interaction) -> bool:
    if is_blacklisted(interaction.user.id) and not is_whitelisted(interaction.user.id):
        embed = create_embed(
            "❌ Accès Refusé",
            "Vous êtes blacklisté et ne pouvez pas utiliser les commandes du bot.",
            COLOR_ERROR
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return False
    return True

# ============================================
# CHECK DES ROLES
# ============================================
async def check_roles(interaction: discord.Interaction, proof_only=False):
    member: discord.Member = interaction.user
    roles = [role.name for role in member.roles]

    if "👑owner" in roles:
        return True
    if "✅client" in roles:
        if proof_only:
            return True
        embed = create_embed(
            "❌ Accès Refusé",
            "Seule la commande /proof est accessible aux clients.",
            COLOR_ERROR
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return False
    embed = create_embed(
        "❌ Accès Refusé",
        "Vous n'avez aucun rôle autorisé pour utiliser les commandes du bot.",
        COLOR_ERROR
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)
    return False

# ============================================
# UTILITAIRE PARSING DUREE
# ============================================
def parse_duration(duree: str) -> timedelta:
    pattern = r"^(\d+)([mhd])$"
    match = re.match(pattern, duree)
    if not match:
        raise ValueError("Format invalide")
    amount, unit = match.groups()
    amount = int(amount)
    if unit == "m":
        return timedelta(minutes=amount)
    elif unit == "h":
        return timedelta(hours=amount)
    elif unit == "d":
        return timedelta(days=amount)
    else:
        raise ValueError("Unité invalide")

# ============================================
# ON READY
# ============================================
@bot.event
async def on_ready():
    print("="*50)
    print(f"✅ Bot connecté ! Nom : {bot.user.name}, ID : {bot.user.id}")
    print(f"🌐 Serveurs : {len(bot.guilds)}")
    print("="*50)

    if not check_tempbans.is_running():
        check_tempbans.start()
        print("⏰ Tâche de vérification des tempbans démarrée")

    try:
        guild = discord.Object(id=GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
        print(f"✅ Commandes slash synchronisées sur le serveur {GUILD_ID}")
    except Exception as e:
        print(f"❌ Erreur lors de la synchronisation des commandes : {e}")

# ============================================
# TEMPBANS LOOP
# ============================================
@tasks.loop(minutes=1)
async def check_tempbans():
    now = datetime.utcnow()
    expired = []

    for user_id, ban_data in tempbans.items():
        unban_time = datetime.fromisoformat(ban_data['unban_time'])
        if now >= unban_time:
            expired.append(user_id)
            guild = bot.get_guild(ban_data['guild_id'])
            if guild:
                try:
                    user = await bot.fetch_user(int(user_id))
                    await guild.unban(user, reason="Tempban expiré automatiquement")
                    print(f"✅ Tempban expiré : {user.name} (ID: {user_id}) débanni")
                except Exception as e:
                    print(f"⚠️ Erreur lors du débannissement de {user_id} : {e}")

    for user_id in expired:
        del tempbans[user_id]
    if expired:
        save_json(TEMPBANS_FILE, tempbans)
        print(f"💾 {len(expired)} tempban(s) nettoyé(s)")

# ============================================
# UTILITAIRE ENVOI EMBED
# ============================================
async def send_embed(interaction, title, desc, color=COLOR_INFO):
    embed = create_embed(title, desc, color)
    await interaction.response.send_message(embed=embed)

# ============================================
# COMMANDE /PROOF
# ============================================
@bot.tree.command(name="proof", description="Poster une review")
@app_commands.describe(user="Utilisateur à reviewer", description="Description", rating="Note 1 à 5", image_url="URL image optionnelle")
@app_commands.choices(rating=[
    app_commands.Choice(name="⭐ (1/5)", value=1),
    app_commands.Choice(name="⭐⭐ (2/5)", value=2),
    app_commands.Choice(name="⭐⭐⭐ (3/5)", value=3),
    app_commands.Choice(name="⭐⭐⭐⭐ (4/5)", value=4),
    app_commands.Choice(name="⭐⭐⭐⭐⭐ (5/5)", value=5),
])
async def proof_command(interaction: discord.Interaction, user: discord.User, description: str, rating: app_commands.Choice[int], image_url: str = None):
    if not await check_blacklist(interaction):
        return
    if not await check_roles(interaction, proof_only=True):
        return

    channel = bot.get_channel(REVIEW_CHANNEL_ID)
    if not channel:
        await interaction.response.send_message("❌ Salon review introuvable.", ephemeral=True)
        return

    stars = "⭐"*rating.value
    embed = discord.Embed(
        title=f"Review from @{user.name}",
        description=f"{description}\n\n**Rating:** {stars} ({rating.value}/5)",
        color=COLOR_REVIEW,
        timestamp=datetime.utcnow()
    )
    embed.set_thumbnail(url=user.display_avatar.url)
    if image_url:
        embed.set_image(url=image_url)
    embed.set_footer(text="Developed by La Zone GFX", icon_url=bot.user.display_avatar.url)
    embed.add_field(name="👤 Utilisateur", value=user.mention, inline=True)
    embed.add_field(name="📝 Posté par", value=interaction.user.mention, inline=True)

    await channel.send(embed=embed)
    await interaction.response.send_message(f"✅ Review postée dans {channel.mention}", ephemeral=True)

# ============================================
# AUTRES COMMANDES OWNER
# ============================================
# Ban
@bot.tree.command(name="ban", description="Bannir définitivement")
@app_commands.describe(user="Utilisateur", raison="Raison")
@app_commands.checks.has_permissions(ban_members=True)
async def ban_command(interaction: discord.Interaction, user: discord.User, raison: str = "Aucune raison spécifiée"):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    try:
        await interaction.guild.ban(user, reason=raison)
        await send_embed(interaction, "🔨 Utilisateur Banni", f"**Utilisateur:** {user.mention}\n**Raison:** {raison}\n**Modérateur:** {interaction.user.mention}", COLOR_ERROR)
    except discord.Forbidden:
        await send_embed(interaction, "❌ Permission refusée", "Impossible de bannir cet utilisateur.", COLOR_ERROR)

# Tempban
@bot.tree.command(name="tempban", description="Bannir temporairement")
@app_commands.describe(user="Utilisateur", duree="Ex: 30m, 2h, 7d", raison="Raison")
@app_commands.checks.has_permissions(ban_members=True)
async def tempban_command(interaction: discord.Interaction, user: discord.User, duree: str, raison: str = "Aucune raison spécifiée"):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    try:
        delta = parse_duration(duree)
        unban_time = datetime.utcnow() + delta
        await interaction.guild.ban(user, reason=f"Tempban: {raison}")
        tempbans[str(user.id)] = {
            "username": str(user),
            "unban_time": unban_time.isoformat(),
            "raison": raison,
            "guild_id": interaction.guild.id,
            "moderateur": str(interaction.user)
        }
        save_json(TEMPBANS_FILE, tempbans)
        await send_embed(interaction, "⏱️ Tempban Appliqué", f"**Utilisateur:** {user.mention}\n**Durée:** {duree}\n**Débannissement:** <t:{int(unban_time.timestamp())}:R>\n**Raison:** {raison}\n**Modérateur:** {interaction.user.mention}", COLOR_WARNING)
    except ValueError:
        await send_embed(interaction, "❌ Format invalide", "Exemple: 30m, 2h, 7d", COLOR_ERROR)
    except discord.Forbidden:
        await send_embed(interaction, "❌ Permission refusée", "Impossible de tempban cet utilisateur.", COLOR_ERROR)

# Unban
@bot.tree.command(name="unban", description="Débannir un utilisateur")
@app_commands.describe(user="Utilisateur à débannir")
async def unban_command(interaction: discord.Interaction, user: discord.User):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    try:
        await interaction.guild.unban(user, reason=f"Unban par {interaction.user}")
        await send_embed(interaction, "✅ Utilisateur débanni", f"{user.mention} a été débanni.", COLOR_SUCCESS)
    except discord.Forbidden:
        await send_embed(interaction, "❌ Permission refusée", "Impossible de débannir cet utilisateur.", COLOR_ERROR)

# Clear
@bot.tree.command(name="clear", description="Supprimer messages")
@app_commands.describe(nombre="Nombre de messages à supprimer (0 = tout)")
async def clear_command(interaction: discord.Interaction, nombre: int = 0):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    try:
        if nombre <= 0:
            deleted = await interaction.channel.purge()
        else:
            deleted = await interaction.channel.purge(limit=nombre)
        await interaction.response.send_message(f"✅ {len(deleted)} message(s) supprimé(s).", ephemeral=True)
    except discord.Forbidden:
        await send_embed(interaction, "❌ Permission refusée", "Impossible de supprimer les messages.", COLOR_ERROR)

# mpall
@bot.tree.command(name="mpall", description="Envoyer message à tous les membres")
@app_commands.describe(message="Message à envoyer")
async def mpall_command(interaction: discord.Interaction, message: str):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    count = 0
    failed = 0
    for member in interaction.guild.members:
        if member.bot:
            continue
        try:
            await member.send(message)
            count += 1
        except:
            failed += 1
    await interaction.response.send_message(f"✅ Envoyé à {count} membre(s), {failed} échec(s).", ephemeral=True)

# Embed
@bot.tree.command(name="embed", description="Envoyer embed personnalisé")
@app_commands.describe(titre="Titre", description="Description", couleur="Hex couleur #FFFFFF", image_url="Image optionnelle", footer="Footer optionnel")
async def embed_command(interaction: discord.Interaction, titre: str, description: str, couleur: str = "#3498DB", image_url: str = None, footer: str = None):
    if not await check_blacklist(interaction) or not await check_roles(interaction):
        return
    try:
        color_int = int(couleur.replace("#",""),16)
    except:
        color_int = COLOR_INFO
    embed = discord.Embed(title=titre, description=description, color=color_int, timestamp=datetime.utcnow())
    if image_url:
        embed.set_image(url=image_url)
    embed.set_footer(text=footer or "Mod Bot • Système de Modération")
    await interaction.response.send_message("✅ Embed envoyé !", ephemeral=True)
    await interaction.channel.send(embed=embed)

# ============================================
# LANCEMENT
# ============================================
if __name__ == "__main__":
    bot.run(TOKEN)
