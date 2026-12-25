import json
import os
import re
import time
import unicodedata
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

# ---------- Réglages ----------
MAX_INSULTES = 3                  # au 3e message insultant...
PERIODE = 60 * 60                 # ...en moins d'une heure
DUREE_MUTE = timedelta(hours=3)   # mute automatique
FICHIER = "data/moderation.json"

INSULTES = [
    "con", "conne", "connard", "connasse", "salope", "salaud", "pute", "putain de toi",
    "fdp", "fils de pute", "fils de chien", "ntm", "nique ta mère", "tg", "ta gueule",
    "ferme ta gueule", "enculé", "enfoiré", "pétasse", "poufiasse", "pouffiasse",
    "batard", "abruti", "débile", "crétin", "bouffon", "trou du cul", "tête de bite",
    "sac à merde", "branleur", "pd", "pédé", "gogol", "mongol",
]


def normaliser(texte):
    """Minuscules, sans accents, et remplace les chiffres utilisés pour tricher."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return texte.translate(str.maketrans("013@$", "oieas"))


def motif(insulte):
    """'con' reconnaît aussi 'cooon', mais pas 'content' ni 'cône' pour 'conne'."""
    mots = []
    for mot in normaliser(insulte).split():
        morceaux = ""
        for groupe in re.finditer(r"(.)\1*", mot):
            lettre, nombre = groupe.group(1), len(groupe.group(0))
            morceaux += re.escape(lettre) + "{%d,}" % nombre
        mots.append(morceaux)
    return r"(?<!\w)" + r"\W+".join(mots) + r"s?(?!\w)"


async def repondre(i, texte):
    await i.response.send_message(texte, ephemeral=True,
                                  allowed_mentions=discord.AllowedMentions.none())


def peut_agir(i, membre):
    """On ne sanctionne pas quelqu'un d'aussi haut que soi ou que le bot."""
    if membre == i.user or membre == i.guild.owner:
        return False
    if membre.top_role >= i.guild.me.top_role:
        return False
    return i.user == i.guild.owner or i.user.top_role > membre.top_role


def role_gerable(i, role):
    if not role.is_assignable():
        return False
    return i.user == i.guild.owner or i.user.top_role > role


class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recents = {}  # (serveur, membre) : heures des insultes
        try:
            with open(FICHIER, encoding="utf-8") as f:
                self.data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {"warns": {}, "mots": [], "logs": {}}
        self.compiler()

    def compiler(self):
        liste = INSULTES + self.data["mots"]
        self.regex = re.compile("|".join(motif(m) for m in liste))

    def sauver(self):
        os.makedirs("data", exist_ok=True)
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def avertir(self, membre, raison):
        cle = f"{membre.guild.id}-{membre.id}"
        liste = self.data["warns"].setdefault(cle, [])
        liste.append(raison)
        self.sauver()
        return len(liste)

    async def log(self, serveur, texte):
        salon = serveur.get_channel(self.data["logs"].get(str(serveur.id), 0))
        if salon:
            await salon.send(texte, allowed_mentions=discord.AllowedMentions.none())

    # ---------- Filtre automatique ----------
    async def verifier(self, message):
        membre = message.author
        if membre.bot or not message.guild or not isinstance(membre, discord.Member):
            return
        if membre.guild_permissions.manage_messages:  # le staff est ignoré
            return
        if not self.regex.search(normaliser(message.content)):
            return
        try:
            await message.delete()
        except discord.HTTPException:
            pass

        cle = (message.guild.id, membre.id)
        maintenant = time.time()
        heures = [t for t in self.recents.get(cle, []) if maintenant - t < PERIODE]
        heures.append(maintenant)
        self.recents[cle] = heures
        self.avertir(membre, "Insulte (automatique)")

        if len(heures) < MAX_INSULTES:
            texte = f"{membre.mention}, pas d'insultes ({len(heures)}/{MAX_INSULTES})."
        else:
            try:
                await membre.timeout(DUREE_MUTE, reason="Insultes répétées")
                texte = f"{membre.mention} est mute pour insultes répétées."
                self.recents[cle] = []
            except discord.HTTPException:
                texte = "Je n'ai pas pu mute ce membre (vérifie mes permissions)."
        await message.channel.send(texte, delete_after=10)
        await self.log(message.guild, f"Filtre : {texte}")

    @commands.Cog.listener()
    async def on_message(self, message):
        await self.verifier(message)

    @commands.Cog.listener()
    async def on_message_edit(self, avant, apres):
        if avant.content != apres.content:
            await self.verifier(apres)

    # ---------- Sanctions ----------
    @app_commands.command(description="Avertir un membre")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warn(self, i: discord.Interaction, membre: discord.Member, raison: str):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        total = self.avertir(membre, raison)
        await repondre(i, f"{membre.mention} averti ({total} au total).")
        await self.log(i.guild, f"{i.user} a averti {membre} : {raison}")

    @app_commands.command(description="Voir les avertissements")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warns(self, i: discord.Interaction, membre: discord.Member):
        liste = self.data["warns"].get(f"{i.guild.id}-{membre.id}", [])
        texte = "\n".join(f"- {r}" for r in liste[-15:]) or "Aucun."
        await repondre(i, f"{len(liste)} avertissement(s)\n{texte}"[:2000])

    @app_commands.command(description="Effacer les avertissements")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def unwarn(self, i: discord.Interaction, membre: discord.Member):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        self.data["warns"].pop(f"{i.guild.id}-{membre.id}", None)
        self.sauver()
        await repondre(i, "Avertissements effacés.")

    @app_commands.command(description="Mute un membre")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def mute(self, i: discord.Interaction, membre: discord.Member,
                   heures: app_commands.Range[int, 1, 672], raison: str = "Aucune"):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        await membre.timeout(timedelta(hours=heures), reason=raison)
        await repondre(i, f"{membre.mention} mute {heures} h.")
        await self.log(i.guild, f"{i.user} a mute {membre} ({heures} h) : {raison}")

    @app_commands.command(description="Enlever un mute")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def unmute(self, i: discord.Interaction, membre: discord.Member):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        await membre.timeout(None)
        await repondre(i, f"{membre.mention} peut reparler.")

    @app_commands.command(description="Expulser un membre")
    @app_commands.default_permissions(kick_members=True)
    @app_commands.guild_only()
    async def kick(self, i: discord.Interaction, membre: discord.Member,
                   raison: str = "Aucune"):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        await membre.kick(reason=raison)
        await repondre(i, f"{membre} expulsé.")
        await self.log(i.guild, f"{i.user} a expulsé {membre} : {raison}")

    @app_commands.command(description="Bannir un membre")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.guild_only()
    async def ban(self, i: discord.Interaction, membre: discord.Member,
                  raison: str = "Aucune"):
        if not peut_agir(i, membre):
            return await repondre(i, "Action impossible sur ce membre.")
        await membre.ban(reason=raison, delete_message_seconds=0)
        await repondre(i, f"{membre} banni.")
        await self.log(i.guild, f"{i.user} a banni {membre} : {raison}")

    @app_commands.command(description="Débannir avec l'ID de la personne")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.guild_only()
    async def unban(self, i: discord.Interaction, id_utilisateur: str):
        if not id_utilisateur.isdigit():
            return await repondre(i, "L'ID ne contient que des chiffres.")
        await i.guild.unban(discord.Object(id=int(id_utilisateur)))
        await repondre(i, "Personne débannie.")

    @app_commands.command(description="Supprimer des messages")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def clear(self, i: discord.Interaction,
                    nombre: app_commands.Range[int, 1, 100]):
        await i.response.defer(ephemeral=True)
        supprimes = await i.channel.purge(limit=nombre)
        await i.followup.send(f"{len(supprimes)} message(s) supprimé(s).", ephemeral=True)

    # ---------- Réglages ----------
    @app_commands.command(description="Ajouter un mot interdit")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def mot_ajouter(self, i: discord.Interaction, mot: str):
        mot = mot.strip().lower()
        if not mot:
            return await repondre(i, "Mot vide.")
        self.data["mots"].append(mot)
        self.compiler()
        self.sauver()
        await repondre(i, "Mot ajouté.")

    @app_commands.command(description="Retirer un mot que tu as ajouté")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def mot_retirer(self, i: discord.Interaction, mot: str):
        mot = mot.strip().lower()
        if mot not in self.data["mots"]:
            return await repondre(i, "Ce mot n'est pas dans tes ajouts.")
        self.data["mots"].remove(mot)
        self.compiler()
        self.sauver()
        await repondre(i, "Mot retiré.")

    @app_commands.command(description="Choisir le salon des logs")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def salon_logs(self, i: discord.Interaction, salon: discord.TextChannel):
        self.data["logs"][str(i.guild.id)] = salon.id
        self.sauver()
        await repondre(i, f"Logs envoyés dans {salon.mention}.")

    # ---------- Rôles ----------
    @app_commands.command(description="Donner un rôle")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def role_donner(self, i: discord.Interaction, membre: discord.Member,
                          role: discord.Role):
        if not role_gerable(i, role):
            return await repondre(i, "Je refuse ce rôle (trop haut ou automatique).")
        await membre.add_roles(role)
        await repondre(i, f"{role.mention} donné à {membre.mention}.")

    @app_commands.command(description="Retirer un rôle")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def role_retirer(self, i: discord.Interaction, membre: discord.Member,
                           role: discord.Role):
        if not role_gerable(i, role):
            return await repondre(i, "Je refuse ce rôle (trop haut ou automatique).")
        await membre.remove_roles(role)
        await repondre(i, f"{role.mention} retiré à {membre.mention}.")

    @app_commands.command(description="Créer un rôle sans permission spéciale")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def role_creer(self, i: discord.Interaction, nom: str):
        role = await i.guild.create_role(name=nom, permissions=discord.Permissions.none())
        await repondre(i, f"{role.mention} créé.")

    @app_commands.command(description="Supprimer un rôle")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def role_supprimer(self, i: discord.Interaction, role: discord.Role):
        if not role_gerable(i, role):
            return await repondre(i, "Je refuse ce rôle (trop haut ou automatique).")
        nom = role.name
        await role.delete()
        await repondre(i, f"Rôle {nom} supprimé.")

    # ---------- Erreurs ----------
    async def cog_app_command_error(self, i: discord.Interaction, error):
        print("Erreur modération :", error)
        if isinstance(error, app_commands.CommandInvokeError):
            error = error.original
        if isinstance(error, discord.Forbidden):
            texte = "Je n'ai pas le droit de faire ça (vérifie mes permissions et la place de mon rôle)."
        elif isinstance(error, discord.NotFound):
            texte = "Introuvable (ID inconnu ou personne non bannie)."
        else:
            texte = "Une erreur est survenue."
        envoyer = i.followup.send if i.response.is_done() else i.response.send_message
        await envoyer(texte, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Moderation(bot))
