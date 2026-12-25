import asyncio
import datetime
import io
import json
import os
import time
import uuid
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

FICHIER = "data/tickets.json"
STYLES = {
    "bleu": discord.ButtonStyle.primary,
    "gris": discord.ButtonStyle.secondary,
    "vert": discord.ButtonStyle.success,
    "rouge": discord.ButtonStyle.danger,
}


def admin(description):
    """Commande réservée à ceux qui peuvent gérer le serveur."""
    def decorer(fonction):
        fonction = app_commands.guild_only()(fonction)
        fonction = app_commands.default_permissions(manage_guild=True)(fonction)
        return app_commands.command(description=description)(fonction)
    return decorer


async def repondre(i, texte, **options):
    await i.response.send_message(texte, ephemeral=True, **options)


class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.en_cours = set()  # évite d'ouvrir 2 tickets en cliquant très vite
        try:
            with open(FICHIER, encoding="utf-8") as f:
                self.data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {}

    def cfg(self, serveur_id):
        config = self.data.setdefault(str(serveur_id), {})
        for cle, defaut in (("logs", None), ("roles_staff", []), ("panneaux", {}),
                            ("tickets", {}), ("compteur", 0)):
            config.setdefault(cle, defaut)
        return config

    def sauver(self):
        os.makedirs("data", exist_ok=True)
        with open(FICHIER, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    # ---------- Outils ----------
    def embed_panneau(self, p):
        return discord.Embed(title=p["titre"], description=p["description"],
                             color=discord.Color.blurple())

    def vue_panneau(self, p):
        vue = discord.ui.View(timeout=None)
        for b in p["boutons"]:
            vue.add_item(discord.ui.Button(
                label=b["texte"], emoji=b["emoji"] or None, style=STYLES[b["couleur"]],
                custom_id=f"ticket_ouvrir:{b['id']}"))
        return vue

    async def maj_message(self, serveur, message_id, p):
        """Met à jour le message du panneau (embed + boutons)."""
        salon = serveur.get_channel(p["salon"])
        message = await salon.fetch_message(int(message_id))
        await message.edit(embed=self.embed_panneau(p),
                           view=self.vue_panneau(p) if p["boutons"] else None)

    def est_staff(self, membre):
        ids = self.cfg(membre.guild.id)["roles_staff"]
        return membre.guild_permissions.manage_channels or any(
            membre.get_role(r) for r in ids)

    async def log(self, serveur, embed, fichier=None):
        salon = serveur.get_channel(self.cfg(serveur.id)["logs"] or 0)
        if not salon:
            return
        options = {"embed": embed}
        if fichier:
            options["file"] = fichier
        try:
            await salon.send(**options)
        except discord.HTTPException:
            pass

    # ---------- Commandes ----------
    @admin("Choisir le salon de logs des tickets")
    async def ticket_config(self, i: discord.Interaction, salon_logs: discord.TextChannel):
        try:
            await salon_logs.send(embed=discord.Embed(
                title="Logs des tickets activés", color=discord.Color.green()))
        except discord.HTTPException:
            return await repondre(i, "Je ne peux pas écrire dans ce salon de logs.")
        config = self.cfg(i.guild.id)
        config["logs"] = salon_logs.id
        self.sauver()
        await repondre(i, f"Logs dans {salon_logs.mention}.")

    @admin("Ajouter un rôle qui voit tous les tickets")
    async def ticket_staff_ajouter(self, i: discord.Interaction, role: discord.Role):
        ids = self.cfg(i.guild.id)["roles_staff"]
        if role.id not in ids:
            ids.append(role.id)
            self.sauver()
        await repondre(i, f"{role.mention} voit maintenant les nouveaux tickets.",
                       allowed_mentions=discord.AllowedMentions.none())

    @admin("Retirer un rôle du staff des tickets")
    async def ticket_staff_retirer(self, i: discord.Interaction, role: discord.Role):
        ids = self.cfg(i.guild.id)["roles_staff"]
        if role.id in ids:
            ids.remove(role.id)
            self.sauver()
        await repondre(i, f"{role.mention} retiré (les tickets déjà ouverts ne changent pas).",
                       allowed_mentions=discord.AllowedMentions.none())

    @admin("Voir les rôles du staff des tickets")
    async def ticket_staff_liste(self, i: discord.Interaction):
        ids = self.cfg(i.guild.id)["roles_staff"]
        texte = " ".join(f"<@&{r}>" for r in ids) or "Aucun (seuls ceux qui ont Gérer les salons voient les tickets)."
        await repondre(i, texte, allowed_mentions=discord.AllowedMentions.none())

    @admin("Publier un panneau de tickets (sans bouton)")
    @app_commands.describe(titre="Nom du panneau",
                           description="Texte du panneau (tape \\n pour un retour à la ligne)",
                           salon="Salon où publier (par défaut : celui-ci)")
    async def ticket_panneau(self, i: discord.Interaction,
                             titre: app_commands.Range[str, 1, 200],
                             description: app_commands.Range[str, 1, 2000],
                             salon: discord.TextChannel = None):
        salon = salon or i.channel
        p = {"salon": salon.id, "titre": titre,
             "description": description.replace("\\n", "\n"), "boutons": []}
        try:
            message = await salon.send(embed=self.embed_panneau(p))
        except discord.HTTPException:
            return await repondre(i, "Je ne peux pas écrire dans ce salon.")
        self.cfg(i.guild.id)["panneaux"][str(message.id)] = p
        self.sauver()
        await repondre(i, f"Panneau publié dans {salon.mention}. "
                          "Ajoute des boutons avec /ticket_bouton_ajouter.")

    @admin("Ajouter un bouton à un panneau")
    @app_commands.describe(panneau="Le panneau", texte="Texte du bouton",
                           emoji="Emoji (facultatif)", couleur="Couleur du bouton")
    async def ticket_bouton_ajouter(self, i: discord.Interaction, panneau: str,
                                    texte: app_commands.Range[str, 1, 80],
                                    emoji: str = None,
                                    couleur: Literal["bleu", "gris", "vert", "rouge"] = "bleu"):
        p = self.cfg(i.guild.id)["panneaux"].get(panneau)
        if not p:
            return await repondre(i, "Panneau introuvable.")
        if len(p["boutons"]) >= 25:
            return await repondre(i, "Maximum 25 boutons.")
        bouton = {"id": uuid.uuid4().hex[:8], "texte": texte,
                  "emoji": (emoji or "").strip() or None, "couleur": couleur}
        p["boutons"].append(bouton)
        await i.response.defer(ephemeral=True)
        try:
            await self.maj_message(i.guild, panneau, p)
        except discord.NotFound:
            p["boutons"].remove(bouton)
            return await i.followup.send("Le message du panneau a été supprimé.", ephemeral=True)
        except discord.HTTPException:
            p["boutons"].remove(bouton)
            return await i.followup.send("Discord a refusé (emoji invalide ?).", ephemeral=True)
        self.sauver()
        await i.followup.send(f"Bouton « {texte} » ajouté.", ephemeral=True)

    @admin("Retirer un bouton d'un panneau")
    async def ticket_bouton_retirer(self, i: discord.Interaction, panneau: str, bouton: str):
        p = self.cfg(i.guild.id)["panneaux"].get(panneau)
        if not p:
            return await repondre(i, "Panneau introuvable.")
        trouve = next((b for b in p["boutons"] if b["id"] == bouton), None)
        if not trouve:
            return await repondre(i, "Bouton introuvable.")
        p["boutons"].remove(trouve)
        await i.response.defer(ephemeral=True)
        try:
            await self.maj_message(i.guild, panneau, p)
        except discord.HTTPException:
            pass
        self.sauver()
        await i.followup.send(f"Bouton « {trouve['texte']} » retiré.", ephemeral=True)

    @ticket_bouton_ajouter.autocomplete("panneau")
    @ticket_bouton_retirer.autocomplete("panneau")
    async def choix_panneau(self, i: discord.Interaction, texte: str):
        panneaux = self.cfg(i.guild.id)["panneaux"]
        return [app_commands.Choice(name=f"{p['titre'][:80]} (#{mid[-4:]})", value=mid)
                for mid, p in panneaux.items()
                if texte.lower() in p["titre"].lower()][:25]

    @ticket_bouton_retirer.autocomplete("bouton")
    async def choix_bouton(self, i: discord.Interaction, texte: str):
        p = self.cfg(i.guild.id)["panneaux"].get(getattr(i.namespace, "panneau", None))
        if not p:
            return []
        return [app_commands.Choice(name=b["texte"][:100], value=b["id"])
                for b in p["boutons"] if texte.lower() in b["texte"].lower()][:25]

    # ---------- Boutons ----------
    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        cid = (i.data or {}).get("custom_id") or ""
        if i.guild is None:
            return
        if cid.startswith("ticket_ouvrir:"):
            await self.ouvrir(i, cid.split(":", 1)[1])
        elif cid == "ticket_fermer":
            await self.demander_fermeture(i)

    async def ouvrir(self, i, bouton_id):
        serveur, config = i.guild, self.cfg(i.guild.id)
        p = config["panneaux"].get(str(i.message.id))
        bouton = next((b for b in (p or {}).get("boutons", []) if b["id"] == bouton_id), None)
        if not bouton:
            return await repondre(i, "Ce bouton n'existe plus.")

        for canal_id, t in list(config["tickets"].items()):
            if t["auteur"] == i.user.id:
                if serveur.get_channel(int(canal_id)):
                    return await repondre(i, f"Tu as déjà un ticket : <#{canal_id}>")
                config["tickets"].pop(canal_id)
        if i.user.id in self.en_cours:
            return await repondre(i, "Patiente un instant…")
        self.en_cours.add(i.user.id)
        await i.response.defer(ephemeral=True)
        try:
            droits = discord.PermissionOverwrite(view_channel=True, send_messages=True,
                                                 read_message_history=True, attach_files=True)
            overwrites = {
                serveur.default_role: discord.PermissionOverwrite(view_channel=False),
                i.user: droits,
                serveur.me: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    manage_channels=True, embed_links=True),
            }
            roles = [r for r in (serveur.get_role(x) for x in config["roles_staff"]) if r]
            for role in roles:
                overwrites[role] = droits
            numero = config["compteur"] + 1
            try:
                canal = await serveur.create_text_channel(
                    f"ticket-{numero:04d}-{i.user.name}", category=i.channel.category,
                    overwrites=overwrites, topic=f"Ticket de {i.user} - {bouton['texte']}",
                    reason=f"Ticket ouvert par {i.user}")
            except discord.Forbidden:
                return await i.followup.send(
                    "Je n'ai pas la permission de créer un salon (Gérer les salons).",
                    ephemeral=True)
            except discord.HTTPException:
                return await i.followup.send(
                    "Impossible de créer le salon (catégorie pleine ?).", ephemeral=True)

            config["compteur"] = numero
            config["tickets"][str(canal.id)] = {
                "auteur": i.user.id, "bouton": bouton["texte"], "ouvert": int(time.time()),
                "numero": numero}
            self.sauver()

            embed = discord.Embed(
                title=f"Ticket #{numero:04d} : {bouton['texte']}", color=discord.Color.green(),
                description=f"{i.user.mention}, explique ta demande. "
                            "Le staff va te répondre bientôt.")
            embed.add_field(name="Type de demande", value=bouton["texte"])
            embed.add_field(name="Ouvert par", value=i.user.mention)
            vue = discord.ui.View(timeout=None)
            vue.add_item(discord.ui.Button(label="Fermer le ticket", emoji="🔒",
                                           style=discord.ButtonStyle.danger,
                                           custom_id="ticket_fermer"))
            content = " ".join([i.user.mention] + [r.mention for r in roles])
            await canal.send(content=content, embed=embed, view=vue,
                             allowed_mentions=discord.AllowedMentions(users=True, roles=True))

            log = discord.Embed(title=f"Ticket #{numero:04d} ouvert", color=discord.Color.green())
            log.add_field(name="Membre", value=f"{i.user.mention} ({i.user.id})")
            log.add_field(name="Bouton utilisé", value=bouton["texte"])
            log.add_field(name="Panneau", value=p["titre"])
            log.add_field(name="Salon", value=canal.mention)
            await self.log(serveur, log)
            await i.followup.send(f"Ticket ouvert : {canal.mention}", ephemeral=True)
        finally:
            self.en_cours.discard(i.user.id)

    async def demander_fermeture(self, i):
        t = self.cfg(i.guild.id)["tickets"].get(str(i.channel.id))
        if not t:
            return await repondre(i, "Ce salon n'est pas un ticket.")
        if i.user.id != t["auteur"] and not self.est_staff(i.user):
            return await repondre(i, "Seul l'auteur ou le staff peut fermer ce ticket.")
        await repondre(i, "Fermer ce ticket ? Le salon sera supprimé.", view=Confirmation(self))

    async def fermer(self, canal, par):
        config = self.cfg(canal.guild.id)
        t = config["tickets"].pop(str(canal.id), None)
        if not t:
            return
        self.sauver()
        lignes = []
        try:
            async for m in canal.history(limit=1000, oldest_first=True):
                texte = m.content + " " + " ".join(a.url for a in m.attachments)
                if texte.strip():
                    lignes.append(f"[{m.created_at:%d/%m/%Y %H:%M}] {m.author} : {texte.strip()}")
        except discord.HTTPException:
            pass
        fichier = None
        if lignes:
            fichier = discord.File(io.BytesIO("\n".join(lignes).encode("utf-8")),
                                   filename=f"{canal.name}.txt")
        duree = datetime.timedelta(seconds=int(time.time()) - t["ouvert"])
        log = discord.Embed(title=f"Ticket #{t.get('numero', 0):04d} fermé", color=discord.Color.red())
        log.add_field(name="Ouvert par", value=f"<@{t['auteur']}>")
        log.add_field(name="Bouton utilisé", value=t["bouton"])
        log.add_field(name="Fermé par", value=par.mention)
        log.add_field(name="Salon", value=canal.name)
        log.add_field(name="Durée", value=str(duree))
        await self.log(canal.guild, log, fichier)
        try:
            await canal.send("Ticket fermé, suppression dans 5 secondes…")
            await asyncio.sleep(5)
            await canal.delete(reason=f"Ticket fermé par {par}")
        except discord.HTTPException:
            pass

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, canal):
        if self.cfg(canal.guild.id)["tickets"].pop(str(canal.id), None):
            self.sauver()


class Confirmation(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=60)
        self.cog = cog

    @discord.ui.button(label="Oui, fermer", style=discord.ButtonStyle.danger)
    async def oui(self, i: discord.Interaction, bouton):
        await i.response.edit_message(content="Fermeture…", view=None)
        await self.cog.fermer(i.channel, i.user)

    @discord.ui.button(label="Annuler")
    async def non(self, i: discord.Interaction, bouton):
        await i.response.edit_message(content="Annulé.", view=None)


async def setup(bot):
    await bot.add_cog(Tickets(bot))
