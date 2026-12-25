
import discord 
from discord.ext import commands
from discord import app_commands
import os 
from dotenv import load_dotenv
load_dotenv()
from keep_alive import keep_alive



class bot(commands.Bot):
    async def setup_hook(self):
        for extension in ["commade", "role","moderation", "info", "bienvenu", "reglement", "ticker", "interaction"]:
            await self.load_extension(f'cogs.{extension}')


print("lancement du bot")
bot = bot(command_prefix='!', intents=discord.Intents.all())
bot.message_content = True

@bot.event
async def on_ready():
    print("bot allumé")
# Commandes utilisables en MP et sur le compte des utilisateurs
    MP_OK = {"avatar", "action", "ship", "juste_prix", "mdp"}
    for commande in bot.tree.walk_commands():
        if commande.name in MP_OK:
            commande.allowed_installs = app_commands.AppInstallationType(guild=True, user=True)
            commande.allowed_contexts = app_commands.AppCommandContext(
                guild=True, dm_channel=True, private_channel=True)
    try:
        sin = await bot.tree.sync()
        print(f"commands syncro: {len(sin)}")
    except Exception as e:
        print(e) 

@bot.listen("on_interaction")
async def on_interaction(i: discord.Interaction):
    print("INTERACTION :" , i.type, getattr(i.command, "name", None))

keep_alive()
bot.run(os.getenv('discord_token'))