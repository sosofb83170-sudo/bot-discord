import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, timedelta
import asyncio
import json
import os
import random
import re
from keep_alive import keep_alive
keep_alive()

# ===================== CONFIG =====================
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = 1382014351187382332
REVIEW_CHANNEL_ID = 1453787171625373729
NOTE_CHANNEL_NAME = "🔢note-tes-créa"

COLOR_SUCCESS = 0x00FF00
COLOR_ERROR = 0xFF0000
COLOR_INFO = 0x3498DB
COLOR_WARNING = 0xFFA500
COLOR_REVIEW = 0x2F3136

BLACKLIST_FILE = "blacklist.json"
WHITELIST_FILE = "whitelist.json"
TEMPBANS_FILE = "tempbans.json"
WARNINGS_FILE = "warnings.json"
BALANCE_FILE = "balance.json"
DAILY_FILE = "daily.json"
GIVEAWAYS_FILE = "giveaways.json"
COOLDOWNS_FILE = "cooldowns.json"

# ===================== JSON UTIL =====================
def load_json(file):
    if os.path.exists(file):
        with open(file,"r",encoding="utf-8") as f:
            return json.load(f)
    return {}
def save_json(file,data):
    with open(file,"w",encoding="utf-8") as f:
        json.dump(data,f,indent=4,ensure_ascii=False)

# ===================== EMBED =====================
def create_embed(title,desc,color=COLOR_INFO,footer="Mod Bot • Système de Modération"):
    e=discord.Embed(title=title,description=desc,color=color,timestamp=datetime.utcnow())
    e.set_footer(text=footer)
    return e
async def send_embed(inter, title, desc, color=COLOR_INFO):
    await inter.response.send_message(embed=create_embed(title,desc,color))

# ===================== BOT INIT =====================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ===================== LOAD DATA =====================
blacklist = load_json(BLACKLIST_FILE)
whitelist = load_json(WHITELIST_FILE)
tempbans = load_json(TEMPBANS_FILE)
warnings = load_json(WARNINGS_FILE)
balance = load_json(BALANCE_FILE)
daily_claims = load_json(DAILY_FILE)
giveaways = load_json(GIVEAWAYS_FILE)
cooldowns = load_json(COOLDOWNS_FILE)

# ===================== PERMISSIONS =====================
def is_blacklisted(uid): return str(uid) in blacklist
def is_whitelisted(uid): return str(uid) in whitelist
async def check_blacklist(inter):
    if is_blacklisted(inter.user.id) and not is_whitelisted(inter.user.id):
        await send_embed(inter,"❌ Accès Refusé","Vous êtes blacklisté.",COLOR_ERROR)
        return False
    return True
async def check_roles(inter,proof_only=False):
    member:discord.Member = inter.user
    roles=[r.name for r in member.roles]
    if "👑owner" in roles: return True
    elif "✅client" in roles:
        if proof_only and inter.command.name=="proof": return True
    await send_embed(inter,"❌ Accès Refusé","Vous n'avez pas la permission.",COLOR_ERROR)
    return False

# ===================== UTIL =====================
def parse_duration(dur:str)->timedelta:
    m=re.match(r"^(\d+)([mhd])$",dur)
    if not m: raise ValueError("Format invalide")
    a,u=m.groups()
    a=int(a)
    return timedelta(minutes=a) if u=="m" else timedelta(hours=a) if u=="h" else timedelta(days=a)
async def add_reactions(msg):
    for r in ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣"]:
        await msg.add_reaction(r)

# ===================== EVENTS =====================
@bot.event
async def on_ready():
    print(f"✅ Bot connecté: {bot.user}")
    if not check_tempbans.is_running(): check_tempbans.start()
    guild = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    await bot.tree.sync(guild=guild)

@bot.event
async def on_message(message):
    if message.author.bot: return
    if message.channel.name==NOTE_CHANNEL_NAME: await add_reactions(message)
    await bot.process_commands(message)

# ===================== TEMPBANS LOOP =====================
@tasks.loop(minutes=1)
async def check_tempbans():
    now=datetime.utcnow()
    expired=[]
    for uid,ban in tempbans.items():
        if now>=datetime.fromisoformat(ban["unban_time"]):
            expired.append(uid)
            g=bot.get_guild(ban["guild_id"])
            if g:
                try: await g.unban(await bot.fetch_user(int(uid)),reason="Tempban expiré")
                except: pass
    for uid in expired: del tempbans[uid]
    if expired: save_json(TEMPBANS_FILE,tempbans)

# ===================== COMMANDES =====================
# /proof
@bot.tree.command(name="proof",description="Poster une review (client seulement)")
@app_commands.describe(user="Utilisateur",description="Description",rating="1 à 5",image_url="URL")
@app_commands.choices(rating=[app_commands.Choice(name=f"{i}⭐",value=i) for i in range(1,6)])
async def proof(inter,user:discord.User,description:str,rating:app_commands.Choice[int],image_url:str=None):
    if not await check_blacklist(inter) or not await check_roles(inter,proof_only=True): return
    ch=bot.get_channel(REVIEW_CHANNEL_ID)
    if not ch: await inter.response.send_message("Salon introuvable",ephemeral=True); return
    stars="⭐"*rating.value
    e=discord.Embed(title=f"Review from @{user.name}",description=f"{description}\n**Rating:** {stars} ({rating.value}/5)",color=COLOR_REVIEW,timestamp=datetime.utcnow())
    e.set_thumbnail(url=user.display_avatar.url)
    if image_url: e.set_image(url=image_url)
    e.set_footer(text="Developed by La Zone GFX",icon_url=bot.user.display_avatar.url)
    e.add_field(name="👤 Utilisateur",value=user.mention,inline=True)
    e.add_field(name="📝 Posté par",value=inter.user.mention,inline=True)
    await ch.send(embed=e)
    await inter.response.send_message(f"✅ Review postée dans {ch.mention}",ephemeral=True)

# /ban
@bot.tree.command(name="ban",description="Bannir définitivement")
@app_commands.describe(user="Utilisateur",raison="Raison")
@app_commands.checks.has_permissions(ban_members=True)
async def ban(inter,user:discord.User,raison:str="Aucune raison"):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    try: await inter.guild.ban(user,reason=raison)
    except: await send_embed(inter,"❌ Erreur","Impossible de bannir",COLOR_ERROR); return
    await send_embed(inter,"🔨 Utilisateur Banni",f"{user.mention}\nRaison:{raison}\nModérateur:{inter.user.mention}",COLOR_ERROR)

# /tempban
@bot.tree.command(name="tempban",description="Bannir temporairement")
@app_commands.describe(user="Utilisateur",duree="30m,2h,7d",raison="Raison")
@app_commands.checks.has_permissions(ban_members=True)
async def tempban(inter,user:discord.User,duree:str,raison:str="Aucune raison"):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    try:
        delta=parse_duration(duree)
        unban=datetime.utcnow()+delta
        await inter.guild.ban(user,reason=f"Tempban: {raison}")
        tempbans[str(user.id)]={"username":str(user),"unban_time":unban.isoformat(),"raison":raison,"guild_id":inter.guild.id,"moderateur":str(inter.user)}
        save_json(TEMPBANS_FILE,tempbans)
        await send_embed(inter,"⏱️ Tempban Appliqué",f"{user.mention}\nDurée:{duree}\nFin:<t:{int(unban.timestamp())}:R>\nRaison:{raison}\nModérateur:{inter.user.mention}",COLOR_WARNING)
    except: await send_embed(inter,"❌ Erreur","Format invalide",COLOR_ERROR)

# /mute
@bot.tree.command(name="mute",description="Timeout")
@app_commands.describe(user="Utilisateur",duree="10m,1h,7d",raison="Raison")
@app_commands.checks.has_permissions(moderate_members=True)
async def mute(inter,user:discord.Member,duree:str,raison:str="Aucune raison"):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    try:
        delta=parse_duration(duree)
        if delta>timedelta(days=28): raise ValueError()
        await user.timeout(delta,reason=raison)
        until=datetime.utcnow()+delta
        await send_embed(inter,"🔇 Utilisateur Mute",f"{user.mention}\nDurée:{duree}\nFin:<t:{int(until.timestamp())}:R>\nRaison:{raison}\nModérateur:{inter.user.mention}",COLOR_WARNING)
    except: await send_embed(inter,"❌ Erreur","Impossible de mute",COLOR_ERROR)

# /unmute
@bot.tree.command(name="unmute",description="Retirer mute")
@app_commands.describe(user="Utilisateur")
@app_commands.checks.has_permissions(moderate_members=True)
async def unmute(inter,user:discord.Member):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    try:
        await user.timeout(None,reason=f"Unmute par {inter.user}")
        await send_embed(inter,"🔊 Unmute",f"{user.mention} peut parler",COLOR_SUCCESS)
    except: await send_embed(inter,"❌ Erreur","Impossible de unmute",COLOR_ERROR)

# /kick
@bot.tree.command(name="kick",description="Expulser")
@app_commands.describe(user="Utilisateur",raison="Raison")
@app_commands.checks.has_permissions(kick_members=True)
async def kick(inter,user:discord.Member,raison:str="Aucune raison"):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    try: await inter.guild.kick(user,reason=raison)
    except: await send_embed(inter,"❌ Erreur","Impossible d'expulser",COLOR_ERROR); return
    await send_embed(inter,"👢 Expulsé",f"{user.mention}\nRaison:{raison}\nModérateur:{inter.user.mention}",COLOR_WARNING)

# /warn
@bot.tree.command(name="warn",description="Avertir")
@app_commands.describe(user="Utilisateur",raison="Raison")
@app_commands.checks.has_permissions(administrator=True)
async def warn(inter,user:discord.User,raison:str="Aucune raison"):
    if not await check_blacklist(inter) or not await check_roles(inter): return
    uid=str(user.id)
    warnings.setdefault(uid,[]).append({"raison":raison,"moderateur":str(inter.user),"date":datetime.utcnow().isoformat()})
    save_json(WARNINGS_FILE,warnings)
    await send_embed(inter,"⚠️ Avertissement",f"{user.mention}\nRaison:{raison}\nModérateur:{inter.user.mention}\nTotal:{len(warnings[uid])}",COLOR_WARNING)

# /clear
@bot.tree.command(name="clear",description="Supprimer messages")
@app_commands.describe(nombre="Nombre ou 0 pour tout")
async def clear(inter,nombre:int=0):
    if not await check_roles(inter): return
    try:
        deleted=await inter.channel.purge(limit=nombre if nombre>0 else None)
        await send_embed(inter,"✅ Messages supprimés",f"{len(deleted)} messages supprimés",COLOR_SUCCESS)
    except: await send_embed(inter,"❌ Erreur","Impossible de supprimer",COLOR_ERROR)

# /mpall
@bot.tree.command(name="mpall",description="MP tous")
@app_commands.describe(message="Message")
async def mpall(inter,message:str):
    if not await check_roles(inter): return
    count=0;failed=0
    for m in inter.guild.members:
        if m.bot: continue
        try: await m.send(message); count+=1
        except: failed+=1
    await send_embed(inter,"✅ Message envoyé",f"{count} réussis, {failed} échoués",COLOR_SUCCESS)

# /unban
@bot.tree.command(name="unban",description="Débannir utilisateur")
@app_commands.describe(user="Utilisateur")
async def unban(inter,user:discord.User):
    if not await check_roles(inter): return
    try: await inter.guild.unban(user,reason=f"Unban par {inter.user}"); await send_embed(inter,"✅ Débanni",f"{user.mention}",COLOR_SUCCESS)
    except: await send_embed(inter,"❌ Erreur","Impossible de unban",COLOR_ERROR)

# /embed
@bot.tree.command(name="embed",description="Créer embed")
@app_commands.describe(titre="Titre",description="Desc",couleur="#3498DB",image_url="URL",footer="Footer")
@app_commands.checks.has_permissions(administrator=True)
async def embed(inter,titre:str,description:str,couleur:str="#3498DB",image_url:str=None,footer:str=None):
    if not await check_blacklist(inter): return
    try: c=int(couleur.replace("#",""),16)
    except: c=COLOR_INFO
    e=discord.Embed(title=titre,description=description,color=c,timestamp=datetime.utcnow())
    if image_url: e.set_image(url=image_url)
    e.set_footer(text=footer or "Mod Bot • Système de Modération")
    await inter.response.send_message("✅ Embed envoyé",ephemeral=True)
    await inter.channel.send(embed=e)

# ===================== COMMANDES DRAFTBOT =====================
# /balance
@bot.tree.command(name="balance",description="Voir solde")
async def balance_cmd(inter):
    if not await check_roles(inter): return
    uid=str(inter.user.id)
    bal=balance.get(uid,0)
    await send_embed(inter,"💰 Balance",f"Vous avez {bal} coins",COLOR_INFO)

# /daily
@bot.tree.command(name="daily",description="Daily coins")
async def daily(inter):
    if not await check_roles(inter): return
    uid=str(inter.user.id)
    last=daily_claims.get(uid)
    now=datetime.utcnow()
    if last and now-datetime.fromisoformat(last)<timedelta(hours=24):
        await send_embed(inter,"❌ Cooldown","Vous devez attendre pour réclamer.",COLOR_WARNING)
        return
    bonus=random.randint(50,300)
    balance[uid]=balance.get(uid,0)+bonus
    daily_claims[uid]=now.isoformat()
    save_json(BALANCE_FILE,balance)
    save_json(DAILY_FILE,daily_claims)
    await send_embed(inter,"💰 Daily Bonus",f"Vous recevez {bonus} coins!",COLOR_SUCCESS)

# /flip
@bot.tree.command(name="flip",description="Pile ou face")
@app_commands.describe(pari="pile/face",mise="Montant")
async def flip(inter,pari:str,mise:int):
    if not await check_roles(inter): return
    uid=str(inter.user.id)
    if balance.get(uid,0)<mise: await send_embed(inter,"❌ Solde insuffisant","Pas assez de coins",COLOR_ERROR); return
    res=random.choice(["pile","face"])
    win=pari.lower()==res
    balance[uid]+=(mise if win else -mise)
    save_json(BALANCE_FILE,balance)
    await send_embed(inter,"🎲 Flip",f"Résultat:{res}\nVous {'gagnez' if win else 'perdez'} {mise} coins.",COLOR_INFO)

# /gamble
@bot.tree.command(name="gamble",description="Parier coins")
@app_commands.describe(mise="Montant")
async def gamble(inter,mise:int):
    if not await check_roles(inter): return
    uid=str(inter.user.id)
    if balance.get(uid,0)<mise: await send_embed(inter,"❌ Solde insuffisant","Pas assez de coins",COLOR_ERROR); return
    gain=round(mise*random.uniform(0,2))
    balance[uid]+=gain-mise
    save_json(BALANCE_FILE,balance)
    await send_embed(inter,"🎰 Gamble",f"Mise:{mise}, Gain:{gain}\n{'Gagné!' if gain>mise else 'Perdu!'}",COLOR_INFO)

# /leaderboard
@bot.tree.command(name="leaderboard",description="Top 10 richesses")
async def leaderboard(inter):
    if not await check_roles(inter): return
    top=sorted(balance.items(),key=lambda x:x[1],reverse=True)[:10]
    txt=""
    for i,(uid,b) in enumerate(top,1):
        u=inter.guild.get_member(int(uid))
        txt+=f"{i}. {u.name if u else uid} - {b} coins\n"
    await send_embed(inter,"🏆 Leaderboard",txt or "Aucun joueur",COLOR_INFO)

# /giveaway
@bot.tree.command(name="giveaway",description="Créer giveaway")
@app_commands.describe(prix="Prix",duree="1h",titre="Titre")
async def giveaway_cmd(inter,prix:str,duree:str,titre:str):
    if not await check_roles(inter): return
    delta=parse_duration(duree)
    end=datetime.utcnow()+delta
    gid=str(len(giveaways)+1)
    giveaways[gid]={"titre":titre,"prix":prix,"end":end.isoformat(),"participants":[]}
    save_json(GIVEAWAYS_FILE,giveaways)
    await send_embed(inter,"🎉 Giveaway créé",f"{titre}\nPrix:{prix}\nFin:<t:{int(end.timestamp())}:R>",COLOR_SUCCESS)

# /enter
@bot.tree.command(name="enter",description="Participer giveaway")
@app_commands.describe(id_giveaway="ID")
async def enter(inter,id_giveaway:str):
    if not await check_roles(inter): return
    if id_giveaway not in giveaways: await send_embed(inter,"❌ Erreur","Giveaway introuvable",COLOR_ERROR); return
    if inter.user.id in giveaways[id_giveaway]["participants"]: await send_embed(inter,"❌ Déjà inscrit","Tu as déjà participé",COLOR_WARNING); return
    giveaways[id_giveaway]["participants"].append(inter.user.id)
    save_json(GIVEAWAYS_FILE,giveaways)
    await send_embed(inter,"✅ Inscrit","Participation confirmée",COLOR_SUCCESS)

# /draw
@bot.tree.command(name="draw",description="Tirer gagnant")
@app_commands.describe(id_giveaway="ID")
async def draw(inter,id_giveaway:str):
    if not await check_roles(inter): return
    if id_giveaway not in giveaways: await send_embed(inter,"❌ Erreur","Giveaway introuvable",COLOR_ERROR); return
    if not giveaways[id_giveaway]["participants"]: await send_embed(inter,"❌ Erreur","Aucun participant",COLOR_WARNING); return
    winner_id=random.choice(giveaways[id_giveaway]["participants"])
    winner=inter.guild.get_member(winner_id)
    await send_embed(inter,"🏆 Gagnant",f"{winner.mention if winner else winner_id} gagne {giveaways[id_giveaway]['prix']}",COLOR_SUCCESS)
    del giveaways[id_giveaway]; save_json(GIVEAWAYS_FILE,giveaways)

# ===================== RUN BOT =====================
bot.run(TOKEN)
