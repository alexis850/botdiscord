import json
import os
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

FICHIER = "data/accueil.json"
DOSSIER = "data/bannieres"
Genre = Literal["bienvenue", "aurevoir"]

DEFAUT = {
    "bienvenue": "Bienvenue {membre} sur **{serveur}** ! Nous sommes {nombre}.",
    "aurevoir": "**{nom}** a quitté {serveur}. À bientôt !",
}


class Accueil(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        try:
            with open(FICHIER, encoding="utf-8") as f:
                self.data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {}

    def sauver(self):
        os.makedirs("data", exist_ok=True)
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    async def envoyer(self, genre, serveur, membre):
        """Envoie le message configuré. Renvoie False s'il n'y a rien à envoyer."""
        reglage = self.data.get(str(serveur.id), {}).get(genre)
        if not reglage:
            return False
        salon = serveur.get_channel(reglage["salon"])
        if not salon:
            return False

        texte = (reglage["texte"]
                 .replace("{membre}", membre.mention)
                 .replace("{nom}", discord.utils.escape_markdown(membre.display_name))
                 .replace("{serveur}", serveur.name)
                 .replace("{nombre}", str(serveur.member_count)))
        couleur = discord.Color.green() if genre == "bienvenue" else discord.Color.red()
        embed = discord.Embed(description=texte[:4096], color=couleur)
        embed.set_thumbnail(url=membre.display_avatar.url)

        options = {"embed": embed}
        chemin = reglage.get("banniere")
        if chemin and os.path.exists(chemin):
            nom = os.path.basename(chemin)
            embed.set_image(url=f"attachment://{nom}")
            options["file"] = discord.File(chemin, filename=nom)
        if genre == "bienvenue":
            options["content"] = membre.mention
        try:
            await salon.send(**options)
        except discord.HTTPException:
            return False
        return True

    @commands.Cog.listener()
    async def on_member_join(self, membre):
        await self.envoyer("bienvenue", membre.guild, membre)

    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload):
        serveur = self.bot.get_guild(payload.guild_id)
        if serveur:
            await self.envoyer("aurevoir", serveur, payload.user)

    @app_commands.command(description="Configurer le message d'arrivée ou de départ")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def accueil_config(self, i: discord.Interaction, genre: Genre,
                             salon: discord.TextChannel,
                             banniere: discord.Attachment = None):
        types = {"image/png": "png", "image/jpeg": "jpg",
                 "image/gif": "gif", "image/webp": "webp"}
        if banniere and (banniere.content_type not in types or banniere.size > 8_000_000):
            return await i.response.send_message(
                "Choisis une image (png, jpg, gif, webp) de moins de 8 Mo.", ephemeral=True)
        ancien = self.data.get(str(i.guild.id), {}).get(genre, {})
        extension = types[banniere.content_type] if banniere else None
        await i.response.send_modal(
            FenetreTexte(self, genre, salon, banniere, extension, ancien))

    @app_commands.command(description="Voir un aperçu avec ton profil")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def accueil_test(self, i: discord.Interaction, genre: Genre):
        await i.response.defer(ephemeral=True)
        ok = await self.envoyer(genre, i.guild, i.user)
        await i.followup.send(
            "Aperçu envoyé." if ok else "Rien envoyé : configure d'abord, ou vérifie mes permissions dans ce salon.",
            ephemeral=True)

    @app_commands.command(description="Désactiver un message")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def accueil_desactiver(self, i: discord.Interaction, genre: Genre):
        self.data.get(str(i.guild.id), {}).pop(genre, None)
        self.sauver()
        await i.response.send_message("Désactivé.", ephemeral=True)


class FenetreTexte(discord.ui.Modal, title="Ton message"):
    def __init__(self, cog, genre, salon, banniere, extension, ancien):
        super().__init__()
        self.cog, self.genre, self.salon = cog, genre, salon
        self.banniere, self.extension, self.ancien = banniere, extension, ancien
        self.texte = discord.ui.TextInput(
            label="{membre} {nom} {serveur} {nombre}",
            style=discord.TextStyle.paragraph,
            default=ancien.get("texte", DEFAUT[genre]),
            max_length=1500)
        self.add_item(self.texte)

    async def on_submit(self, i: discord.Interaction):
        await i.response.defer(ephemeral=True)
        chemin = self.ancien.get("banniere")  # on garde l'ancienne bannière
        if self.banniere:
            os.makedirs(DOSSIER, exist_ok=True)
            chemin = f"{DOSSIER}/{i.guild.id}_{self.genre}.{self.extension}"
            await self.banniere.save(chemin)
        reglages = self.cog.data.setdefault(str(i.guild.id), {})
        reglages[self.genre] = {"salon": self.salon.id, "texte": self.texte.value,
                                "banniere": chemin}
        self.cog.sauver()
        await i.followup.send(
            f"Enregistré pour {self.salon.mention}. Teste avec /accueil_test.",
            ephemeral=True)


async def setup(bot):
    await bot.add_cog(Accueil(bot))
