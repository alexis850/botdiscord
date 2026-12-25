import os
import json
import discord
from discord import app_commands
from discord.ext import commands

# Les rôles réaction déjà publiés (gardés même après un redémarrage)
try:
    with open("roles.json", encoding="utf-8") as f:
        messages = json.load(f)
except FileNotFoundError:
    messages = {}


def permis(role):
    """Refuse les rôles de modération et ceux que le bot ne peut pas donner."""
    p = role.permissions
    dangereux = any([p.administrator, p.manage_guild, p.manage_roles,
                     p.manage_channels, p.manage_messages, p.manage_webhooks,
                     p.kick_members, p.ban_members, p.moderate_members,
                     p.mention_everyone])
    return role.is_assignable() and not dangereux


# ---------- La petite fenêtre "Ajouter" ----------
class Ajout(discord.ui.Modal):
    def __init__(self, panneau):
        super().__init__(title="Ajouter un rôle")
        self.panneau = panneau
        titre = "Emoji" if panneau.style == "emoji" else "Question du menu"
        self.cle = discord.ui.TextInput(max_length=100)
        self.role = discord.ui.RoleSelect()
        self.add_item(discord.ui.Label(text=titre, component=self.cle))
        self.add_item(discord.ui.Label(text="Rôle", component=self.role))

    async def on_submit(self, i: discord.Interaction):
        if not self.panneau.ajouter_choix(self.cle.value, self.role.values[0]):
            return await i.response.send_message(
                "Impossible d'ajouter (rôle refusé ou limite atteinte).", ephemeral=True)
        await i.response.edit_message(content=self.panneau.apercu())


# ---------- L'aperçu avec les deux boutons ----------
class Panneau(discord.ui.View):
    def __init__(self, style, descriptif):
        super().__init__(timeout=900)
        self.style = style            # "emoji" ou "menu"
        self.descriptif = descriptif
        self.choix = {}

    def ajouter_choix(self, cle, role):
        cle = cle.strip()
        if not cle or not permis(role):
            return False
        if self.style == "emoji":
            if len(self.choix) >= 20 and cle not in self.choix:
                return False
            self.choix[cle] = role.id
        else:
            if len(self.choix) >= 5 and cle not in self.choix:
                return False
            roles = self.choix.setdefault(cle, [])
            if role.id not in roles:
                if len(roles) >= 25:
                    return False
                roles.append(role.id)
        return True

    def apercu(self):
        lignes = [self.descriptif]
        for cle, valeur in self.choix.items():
            if self.style == "emoji":
                lignes.append(f"{cle} <@&{valeur}>")
            else:
                roles = ", ".join(f"<@&{r}>" for r in valeur)
                lignes.append(f"**{cle}** : {roles}")
        return "\n".join(lignes)[:2000]

    @discord.ui.button(label="Ajouter", style=discord.ButtonStyle.primary)
    async def ajouter(self, i: discord.Interaction, bouton):
        await i.response.send_modal(Ajout(self))

    @discord.ui.button(label="Publier", style=discord.ButtonStyle.success)
    async def publier(self, i: discord.Interaction, bouton):
        await i.response.defer()
        self.stop()
        if self.style == "emoji":
            await self.publier_reactions(i)
        else:
            await self.publier_menus(i)
        await i.edit_original_response(content="Publié !", view=None)

    async def publier_reactions(self, i):
        message = await i.channel.send(self.descriptif)
        acceptes = {}
        for emoji, role_id in self.choix.items():
            try:
                await message.add_reaction(emoji)
                acceptes[emoji] = role_id
            except discord.HTTPException:
                await i.followup.send(f"Emoji refusé : {emoji}", ephemeral=True)
        self.choix = acceptes
        await message.edit(content=self.descriptif,
                           allowed_mentions=discord.AllowedMentions.none())
        messages[str(message.id)] = acceptes
        with open("roles.json", "w", encoding="utf-8") as f:
            json.dump(messages, f)

    async def publier_menus(self, i):
        vue = discord.ui.View(timeout=None)
        for numero, (question, roles) in enumerate(self.choix.items()):
            menu = discord.ui.Select(custom_id=f"menu_{numero}", placeholder=question,
                                     min_values=0, max_values=len(roles))
            for role_id in roles:
                menu.add_option(label=i.guild.get_role(role_id).name, value=str(role_id))
            vue.add_item(menu)
        await i.channel.send(embed=discord.Embed(description=self.descriptif), view=vue)


# ---------- Les commandes ----------
async def demarrer(i, style, descriptif, cle, role):
    panneau = Panneau(style, descriptif)
    if not panneau.ajouter_choix(cle, role):
        return await i.response.send_message("Ce rôle est refusé.", ephemeral=True)
    await i.response.send_message(panneau.apercu(), view=panneau, ephemeral=True)


class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Rôles avec des réactions emoji")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def reaction(self, i: discord.Interaction, descriptif: app_commands.Range[str, 1, 1000],
                       emoji: str, role: discord.Role):
        await demarrer(i, "emoji", descriptif, emoji, role)

    @app_commands.command(description="Rôles avec des menus déroulants")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    async def selection(self, i: discord.Interaction, descriptif: app_commands.Range[str, 1, 1000],
                        question: app_commands.Range[str, 1, 100], role: discord.Role):
        await demarrer(i, "menu", descriptif, question, role)

    # ---------- Donner les rôles : menus ----------
    @commands.Cog.listener()
    async def on_interaction(self, i: discord.Interaction):
        custom_id = (i.data or {}).get("custom_id", "")
        if not custom_id.startswith("menu_"):
            return
        await i.response.defer(ephemeral=True)
        for ligne in i.message.components:
            for menu in ligne.children:
                if menu.custom_id != custom_id:
                    continue
                for option in menu.options:
                    role = i.guild.get_role(int(option.value))
                    if role is None:
                        continue
                    if option.value in i.data["values"]:
                        await i.user.add_roles(role)
                    else:
                        await i.user.remove_roles(role)
        await i.followup.send("Rôles mis à jour !", ephemeral=True)

    # ---------- Donner les rôles : réactions ----------
    async def changer(self, p, ajout):
        role_id = messages.get(str(p.message_id), {}).get(str(p.emoji))
        if role_id is None or p.user_id == self.bot.user.id:
            return
        serveur = self.bot.get_guild(p.guild_id)
        membre = await serveur.fetch_member(p.user_id)
        role = serveur.get_role(role_id)
        if role is None:
            return
        if ajout:
            await membre.add_roles(role)
        else:
            await membre.remove_roles(role)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p):
        await self.changer(p, True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, p):
        await self.changer(p, False)


async def setup(bot):
    await bot.add_cog(Roles(bot))
