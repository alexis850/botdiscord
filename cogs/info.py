import discord
from discord import app_commands
from discord.ext import commands
from discord.utils import format_dt


def fiche(titre, champs, couleur=discord.Color.blurple(), image=None):
    """Construit un joli encadré à partir d'une liste (nom, valeur)."""
    embed = discord.Embed(title=titre, color=couleur)
    for nom, valeur in champs:
        embed.add_field(name=nom, value=str(valeur)[:1024] or "Aucun")
    if image:
        embed.set_thumbnail(url=image)
    return embed


class Info(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(description="Infos sur un membre")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def user_info(self, i: discord.Interaction, membre: discord.Member = None):
        membre = membre or i.user
        roles = [r.mention for r in reversed(membre.roles[1:])]
        texte_roles = " ".join(roles[:30])
        if len(roles) > 30:
            texte_roles += f" (+{len(roles) - 30})"
        champs = [
            ("Nom", membre),
            ("ID", membre.id),
            ("Bot", "Oui" if membre.bot else "Non"),
            ("Compte créé", format_dt(membre.created_at, "D")),
            ("Arrivé ici", format_dt(membre.joined_at, "D") if membre.joined_at else "Inconnu"),
            ("Rôle le plus haut", membre.top_role.mention),
            (f"Rôles ({len(roles)})", texte_roles),
        ]
        await i.response.send_message(embed=fiche(
            membre.display_name, champs, membre.color, membre.display_avatar.url))

    @app_commands.command(description="Infos sur un rôle")
    @app_commands.guild_only()
    async def role_info(self, i: discord.Interaction, role: discord.Role):
        p = role.permissions
        importantes = {
            "Administrateur": p.administrator,
            "Gérer le serveur": p.manage_guild,
            "Gérer les rôles": p.manage_roles,
            "Gérer les salons": p.manage_channels,
            "Gérer les messages": p.manage_messages,
            "Exclure temporairement": p.moderate_members,
            "Expulser": p.kick_members,
            "Bannir": p.ban_members,
        }
        champs = [
            ("ID", role.id),
            ("Membres", len(role.members)),
            ("Couleur", role.color),
            ("Créé le", format_dt(role.created_at, "D")),
            ("Position", role.position),
            ("Mentionnable", "Oui" if role.mentionable else "Non"),
            ("Affiché à part", "Oui" if role.hoist else "Non"),
            ("Permissions importantes", ", ".join(n for n, ok in importantes.items() if ok)),
        ]
        await i.response.send_message(embed=fiche(role.name, champs, role.color))

    @app_commands.command(description="Infos sur le serveur")
    @app_commands.guild_only()
    async def serveur_info(self, i: discord.Interaction):
        g = i.guild
        champs = [
            ("ID", g.id),
            ("Propriétaire", f"<@{g.owner_id}>"),
            ("Créé le", format_dt(g.created_at, "D")),
            ("Membres", g.member_count),
            ("Rôles", len(g.roles) - 1),
            ("Salons textuels", len(g.text_channels)),
            ("Salons vocaux", len(g.voice_channels)),
            ("Catégories", len(g.categories)),
            ("Emojis", len(g.emojis)),
            ("Boosts", f"{g.premium_subscription_count} (niveau {g.premium_tier})"),
        ]
        icone = g.icon.url if g.icon else None
        await i.response.send_message(embed=fiche(g.name, champs, image=icone))

    @app_commands.command(description="Infos sur un salon textuel")
    @app_commands.guild_only()
    async def salon_info(self, i: discord.Interaction, salon: discord.TextChannel = None):
        salon = salon or i.channel
        if not isinstance(salon, discord.TextChannel) or not salon.permissions_for(i.user).view_channel:
            return await i.response.send_message("Choisis un salon textuel.", ephemeral=True)
        champs = [
            ("ID", salon.id),
            ("Catégorie", salon.category or "Aucune"),
            ("Créé le", format_dt(salon.created_at, "D")),
            ("Mode lent", f"{salon.slowmode_delay} s"),
            ("Sujet", salon.topic or "Aucun"),
        ]
        await i.response.send_message(embed=fiche(f"#{salon.name}", champs))

    @app_commands.command(description="Voir l'avatar d'un membre")
    async def avatar(self, i: discord.Interaction, membre: discord.User = None):
        membre = membre or i.user
        embed = discord.Embed(title=f"Avatar de {membre.display_name}")
        embed.set_image(url=membre.display_avatar.url)
        await i.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(Info(bot))
