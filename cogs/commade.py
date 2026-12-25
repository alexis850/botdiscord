import datetime
import discord 
from discord import app_commands
import string
import random
from dotenv import load_dotenv
from discord.ext import commands
load_dotenv()

class commandCog(commands.Cog):
   def  __init__(self, bot):
       self.bot = bot

   @commands.Cog.listener()
   async def on_message(self, message: discord.Message):
        bonjour = ["bonjour","bonjours", "cc", "salut","slt","bjr","cc cv", "koukou", "ava", "koukou ava", "coucou", "sa va","cha va"]
        ava = ["ava ett", "ava", "sa va","sa va ett","cv ett", "cc cv", "cv", "cha va"]
        if message.author.bot:
            return
        
        if message.content.lower() in bonjour:
            channel = self.bot.get_channel(1503453549990903808)
            await channel.send(f"Comment tu vas {message.author.mention} ?")
        
        if message.content.lower() in ava :
            channel = self.bot.get_channel(1503453549990903808)
            await channel.send(f"moi je vais bien et je suis content que tu aille bien {message.author.mention}")
        await self.bot.process_commands(message)

   @commands.command(name="youtube", description="video youtbe")
   async def youtube(self, ctx):
        await ctx.send("voici la video: https://youtu.be/A6d4We0cbX0?si=hSGZwjG4UQysOyzh")

   @commands.command (source="source bot",description="source de la structure du bot")
   async def source(self, ctx):
        await ctx.send("la soucre principal de la créaction du bot est: https://discordpy.readthedocs.io/en/stable/")

   @app_commands.command (name='avertire_la_personne', description='tu as fait des inslute provocation ou tout autre chose malveilante')
   @app_commands.default_permissions(moderate_members=True)
   @app_commands.guild_only() 
   async def avertissement(self, interaction: discord.Interaction, member: discord.Member ):
        await interaction.response.send_message("message envoyé")
        await member.send("tu as fait des inslute provocation ou tout autre chose malveilante si tu continue a faire se type de chose des sanction seront appliquer")

  
   @app_commands.command(name="juste_prix", description="jeux ou il faut deviner le nombre")
   async def juste_prix(self, interaction: discord.Interaction):
        juste_pris= random.randint(1, 1000)
        nombre = 0
        total = 0
        await interaction.response.send_message("j'ai choise un nombre entre 1 et 1000 dite un nombre")
        def check(message):
            return message.author == interaction.user and message.channel == interaction.channel and message.content.isdigit()
        while nombre != juste_pris:
            message = await self.bot.wait_for('message', check=check)
            nombre = int(message.content)
            total += 1
            if nombre > juste_pris:
                await message.channel.send("c'est moins")
            elif nombre < juste_pris:
                await message.channel.send("c'est plus")
        await interaction.channel.send(f"bravo le nombre était {juste_pris} votre total d'essais {total} pour une autre partie refaite la commande")

  
   @app_commands.command(name="mdp", description="un générateur de mots de pass")
   async def mdp (self, interaction: discord.Interaction, longueur: int=12):
        if longueur<12:
            await interaction.response.send_message("votre demande de caractére et trop court")
            return
        
        carateres = string.ascii_letters + string.digits + string.punctuation
        password = ''.join(random.choice(carateres)for i in range(longueur))
        await interaction.response.send_message(f"ton mots de passe de {longueur} carateres : || {password} || ", ephemeral=True)

async def setup(bot):
    await bot.add_cog(commandCog(bot))


