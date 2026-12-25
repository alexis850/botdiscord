import json
import os

import discord
from discord import app_commands
from discord.ext import commands

FICHIER = "data/reglement.json"
DOSSIER = "data/reglement"
TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}


def admin(description):
    """Commande réservée à ceux qui peuvent gérer le serveur."""
    def decorer(fonction):
        fonction = app_commands.guild_only()(fonction)
        fonction = app_commands.default_permissions(manage_guild=True)(fonction)
        return app_commands.command(description=description)(fonction)
    return decorer


async def repondre(i, texte, **options):
    await i.response.send_message(texte, ephemeral=True, **options)


def role_sans_danger(role):
    p = role.permissions
    dangereux = any([p.administrator, p.manage_guild, p.manage_roles, p.manage_channels,
                     p.manage_messages, p.kick_members, p.ban_members,
                     p.moderate_members, p.mention_everyone, p.manage_webhooks])
    return role.is_assignable() and not dangereux


class Reglement(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        try:
            with open(FICHIER, encoding="utf-8") as f:
                self.data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {}

    def config(self, serveur_id):
        return self.data.setdefault(str(serveur_id), {
            "titre": "Règlement du serveur", "intro": "Merci de respecter ces règles.",
            "regles": [], "image": None, "vignette": None, "role": None})

    def sauver(self):
        os.makedirs("data", exist_ok=True)
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def construire(self, config):
        """Découpe le règlement en plusieurs encadrés pour respecter les limites Discord."""
        embeds = [discord.Embed(title=config["titre"], description=config["intro"],
                                color=discord.Color.blurple())]
        for numero, r in enumerate(config["regles"], start=1):
            nom = f"{r['emoji']} {numero}. {r['titre']}".strip()
            if len(embeds[-1]) + len(nom) + len(r["texte"]) > 5500:
                embeds.append(discord.Embed(color=discord.Color.blurple()))
            embeds[-1].add_field(name=nom, value=r["texte"], inline=False)
        return embeds

    async def envoyer(self, config, envoi, bouton=True):
        embeds = self.construire(config)
        for position, embed in enumerate(embeds):
            options = {"embed": embed}
            fichiers = []
            voulues = []
            if position == 0:
                voulues.append(("vignette", embed.set_thumbnail))
            if position == len(embeds) - 1:
                voulues.append(("image", embed.set_image))
                if bouton and config["role"]:
                    vue = discord.ui.View(timeout=None)
                    vue.add_item(discord.ui.Button(
                        label="J'accepte le règlement", emoji="✅",
                        style=discord.ButtonStyle.success, custom_id="reglement_accepter"))
                    options["view"] = vue
            for cle, placer in voulues:
                chemin = config[cle]
                if chemin and os.path.exists(chemin):
                    nom = os.path.basename(chemin)
                    placer(url=f"attachment://{nom}")
                    fichiers.append(discord.File(chemin, filename=nom))
            if fichiers:
                options["files"] = fichiers
            await envoi(**options)

    # ---------- Les règles ----------
    @admin("Ajouter une règle")
    async def regle_ajouter(self, i: discord.Interaction):
        if len(self.config(i.guild.id)["regles"]) >= 25:
            return await repondre(i, "Maximum 25 règles.")
        await i.response.send_modal(FenetreRegle(self))

    @admin("Modifier une règle")
    async def regle_modifier(self, i: discord.Interaction,
                             numero: app_commands.Range[int, 1, 25]):
        regles = self.config(i.guild.id)["regles"]
        if numero > len(regles):
            return await repondre(i, "Cette règle n'existe pas.")
        await i.response.send_modal(FenetreRegle(self, numero - 1, regles[numero - 1]))

    @admin("Supprimer une règle")
    async def regle_supprimer(self, i: discord.Interaction,
                              numero: app_commands.Range[int, 1, 25]):
        regles = self.config(i.guild.id)["regles"]
        if numero > len(regles):
            return await repondre(i, "Cette règle n'existe pas.")
        retiree = regles.pop(numero - 1)
        self.sauver()
        await repondre(i, f"Règle « {retiree['titre']} » supprimée.")

    # ---------- L'apparence ----------
    @admin("Changer le titre, le texte, les images et le rôle")
    async def reglement_style(self, i: discord.Interaction,
                              titre: app_commands.Range[str, 1, 200] = None,
                              intro: app_commands.Range[str, 1, 1000] = None,
                              image: discord.Attachment = None,
                              vignette: discord.Attachment = None,
                              role: discord.Role = None):
        for fichier in (image, vignette):
            if fichier and (fichier.content_type not in TYPES or fichier.size > 4_000_000):
                return await repondre(i, "Images png, jpg, gif ou webp de moins de 4 Mo.")
        if role and i.user != i.guild.owner and (
                not role.is_assignable() or role >= i.user.top_role):
            return await repondre(i, "Je refuse ce rôle (trop haut ou trop puissant).")
        await i.response.defer(ephemeral=True)
        config = self.config(i.guild.id)
        if titre:
            config["titre"] = titre
        if intro:
            config["intro"] = intro
        if role:
            config["role"] = role.id
        for cle, fichier in (("image", image), ("vignette", vignette)):
            if fichier:
                os.makedirs(DOSSIER, exist_ok=True)
                chemin = f"{DOSSIER}/{i.guild.id}_{cle}.{TYPES[fichier.content_type]}"
                await fichier.save(chemin)
                config[cle] = chemin
        self.sauver()
        await i.followup.send("Enregistré.", ephemeral=True)

    @admin("Aperçu visible par toi seul")
    async def reglement_voir(self, i: discord.Interaction):
        await i.response.defer(ephemeral=True)

        async def envoi(**options):
            await i.followup.send(ephemeral=True, **options)

        await self.envoyer(self.config(i.guild.id), envoi, bouton=False)

    @admin("Publier le règlement dans un salon")
    async def reglement_publier(self, i: discord.Interaction, salon: discord.TextChannel):
        config = self.config(i.guild.id)
        if not config["regles"]:
            return await repondre(i, "Ajoute d'abord une règle.")
        await i.response.defer(ephemeral=True)
        try:
            await self.envoyer(config, salon.send)
        except discord.Forbidden:
            return await i.followup.send("Je ne peux pas écrire dans ce salon.",
                                         ephemeral=True)
        await i.followup.send(f"Publié dans {salon.mention}.", ephemeral=True)

    # ---------- Bouton « J'accepte » ----------
    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        if (i.data or {}).get("custom_id") != "reglement_accepter":
            return
        role = i.guild.get_role(self.config(i.guild.id)["role"] or 0)
        if role is None or not role.is_assignable():
            return await repondre(i, "Rôle indisponible, préviens le staff.")
        try:
            await i.user.add_roles(role)
        except discord.Forbidden:
            return await repondre(i, "Je n'ai pas la permission de donner ce rôle.")
        await repondre(i, "Merci, règlement accepté !")


class FenetreRegle(discord.ui.Modal, title="Règle"):
    def __init__(self, cog, position=None, regle=None):
        super().__init__()
        self.cog, self.position = cog, position
        regle = regle or {}
        self.titre = discord.ui.TextInput(label="Titre", max_length=100,
                                          default=regle.get("titre"))
        self.texte = discord.ui.TextInput(label="Texte", max_length=500,
                                          style=discord.TextStyle.paragraph,
                                          default=regle.get("texte"))
        self.emoji = discord.ui.TextInput(label="Emoji (facultatif)", max_length=60,
                                          required=False, default=regle.get("emoji"))
        for champ in (self.titre, self.texte, self.emoji):
            self.add_item(champ)

    async def on_submit(self, i: discord.Interaction):
        regles = self.cog.config(i.guild.id)["regles"]
        regle = {"titre": self.titre.value, "texte": self.texte.value,
                 "emoji": self.emoji.value.strip()}
        if self.position is not None and self.position < len(regles):
            regles[self.position] = regle
        elif len(regles) < 25:
            regles.append(regle)
        self.cog.sauver()
        await repondre(i, "Règle enregistrée ! Une autre ?", view=Suite(self.cog))


class Suite(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=600)
        self.cog = cog

    @discord.ui.button(label="Ajouter une autre règle", style=discord.ButtonStyle.primary)
    async def encore(self, i: discord.Interaction, bouton):
        await i.response.send_modal(FenetreRegle(self.cog))

    @discord.ui.button(label="Plus tard")
    async def stop_ici(self, i: discord.Interaction, bouton):
        await i.response.edit_message(content="D'accord !", view=None)


async def setup(bot):
    await bot.add_cog(Reglement(bot))
