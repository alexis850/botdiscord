import asyncio
import io
import math
import random

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageDraw

API = "https://nekos.best/api/v2/"

# nom affiché : (clé de l'API, phrase)
ACTIONS = {
    "Câlin": ("hug", "{a} fait un câlin à {b}"),
    "Gros câlin": ("cuddle", "{a} serre {b} dans ses bras"),
    "Bisou": ("kiss", "{a} fait un bisou à {b}"),
    "Petit bisou": ("peck", "{a} fait un petit bisou à {b}"),
    "Main dans la main": ("handhold", "{a} prend la main de {b}"),
    "Caresse": ("pat", "{a} caresse la tête de {b}"),
    "Checke": ("highfive", "{a} checke {b}"),
    "Poignée de main": ("handshake", "{a} serre la main de {b}"),
    "Coucou": ("wave", "{a} fait coucou à {b}"),
    "Faire à manger": ("feed", "{a} donne à manger à {b}"),
    "Chatouilles": ("tickle", "{a} chatouille {b}"),
    "Tapoter": ("poke", "{a} tapote {b}"),
    "Clin d'oeil": ("wink", "{a} fait un clin d'oeil à {b}"),
    "Rougir": ("blush", "{a} rougit devant {b}"),
    "Sourire": ("smile", "{a} sourit à {b}"),
    "Danser": ("dance", "{a} danse avec {b}"),
    "Mordre": ("bite", "{a} mord {b}"),
    "Gifler": ("slap", "{a} gifle {b}"),
    "Bonk": ("bonk", "{a} donne un bonk à {b}"),
}
DOUX = ["hug", "cuddle", "kiss", "peck", "handhold", "pat", "highfive", "handshake",
        "wave", "feed", "tickle", "poke", "wink", "blush", "smile", "dance"]
PHRASES = {cle: phrase for cle, phrase in ACTIONS.values()}
CHOIX = [app_commands.Choice(name="Au hasard (gentil)", value="hasard")] + [
    app_commands.Choice(name=nom, value=cle) for nom, (cle, _) in ACTIONS.items()][:24]


def rond(image, taille):
    """Découpe une image en cercle (bords lissés)."""
    image = image.convert("RGBA").resize((taille, taille), Image.LANCZOS)
    grand = Image.new("L", (taille * 4, taille * 4), 0)
    ImageDraw.Draw(grand).ellipse((0, 0, taille * 4 - 1, taille * 4 - 1), fill=255)
    image.putalpha(grand.resize((taille, taille), Image.LANCZOS))
    return image


def coeur(taille):
    """Dessine un coeur rouge avec des bords lisses."""
    g = taille * 4
    points = []
    for k in range(361):
        t = math.radians(k)
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        points.append((g / 2 + x * g / 36, g / 2 - y * g / 36 - g * 0.03))
    calque = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    ImageDraw.Draw(calque).polygon(points, fill=(235, 40, 70, 255),
                                   outline=(255, 255, 255, 255), width=g // 40)
    return calque.resize((taille, taille), Image.LANCZOS)


def fabriquer(octets_a, octets_b):
    taille, largeur, hauteur = 256, 800, 300
    toile = Image.new("RGBA", (largeur, hauteur), (0, 0, 0, 0))
    y = (hauteur - taille) // 2
    toile.paste(rond(Image.open(io.BytesIO(octets_a)), taille), (30, y),
                rond(Image.open(io.BytesIO(octets_a)), taille))
    toile.paste(rond(Image.open(io.BytesIO(octets_b)), taille), (largeur - 30 - taille, y),
                rond(Image.open(io.BytesIO(octets_b)), taille))
    c = coeur(170)
    toile.paste(c, ((largeur - 170) // 2, (hauteur - 170) // 2), c)
    sortie = io.BytesIO()
    toile.save(sortie, "PNG")
    sortie.seek(0)
    return sortie


class Interactions(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.session = None

    async def cog_load(self):
        self.session = aiohttp.ClientSession(
            headers={"User-Agent": "discord-bot-perso/1.0"},
            timeout=aiohttp.ClientTimeout(total=10))

    async def cog_unload(self):
        if self.session:
            await self.session.close()

    @app_commands.command(description="Câlin, bisou, caresse... avec un GIF au hasard")
    @app_commands.guild_only()
    @app_commands.describe(type="L'action à faire", membre="La personne visée")
    @app_commands.choices(type=CHOIX)
    async def action(self, i: discord.Interaction, type: app_commands.Choice[str],
                     membre: discord.User):
        cle = random.choice(DOUX) if type.value == "hasard" else type.value
        await i.response.defer()
        try:
            async with self.session.get(API + cle) as r:
                r.raise_for_status()
                resultat = (await r.json())["results"][0]
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, IndexError):
            return await i.followup.send("Impossible de trouver un GIF, réessaie !",
                                         ephemeral=True)
        if membre == i.user:
            phrase = PHRASES[cle].format(a=i.user.mention, b="lui-même")
        else:
            phrase = PHRASES[cle].format(a=i.user.mention, b=membre.mention)
        embed = discord.Embed(description=phrase, color=discord.Color(0xFF69B4))
        embed.set_image(url=resultat["url"])
        if resultat.get("anime_name"):
            embed.set_footer(text=f"Anime : {resultat['anime_name']}")
        await i.followup.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Les photos de profil de deux membres avec un coeur")
    @app_commands.guild_only()
    async def ship(self, i: discord.Interaction, membre1: discord.User,
                   membre2: discord.User):
        await i.response.defer()
        try:
            a = await membre1.display_avatar.replace(size=256, format="png").read()
            b = await membre2.display_avatar.replace(size=256, format="png").read()
            image = await asyncio.to_thread(fabriquer, a, b)
        except (discord.HTTPException, OSError):
            return await i.followup.send("Impossible de récupérer les photos.", ephemeral=True)
        embed = discord.Embed(description=f"{membre1.mention} \N{HEAVY BLACK HEART} {membre2.mention}",
                              color=discord.Color.red())
        embed.set_image(url="attachment://ship.png")
        await i.followup.send(embed=embed, file=discord.File(image, "ship.png"),
                              allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Interactions(bot))
