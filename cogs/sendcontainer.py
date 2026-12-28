from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands
from ui_components import V2ResponseView, build_v2_container, normalize_banner_url


class SendCog(commands.GroupCog, group_name="send"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="container",
        description="Send a Components V2 container message with optional banner.",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        message="Message inside the container (supports \n and #, ## headers)",
        banner="Optional banner image attachment",
    )
    async def container(
        self,
        interaction: discord.Interaction,
        message: str,
        banner: Optional[discord.Attachment] = None,
    ):
        target = interaction.channel
        if not isinstance(target, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                view=V2ResponseView(
                    title="<a:09_cross_mark:1587089116925796562> Invalid Channel",
                    body="Cannot send a container in this channel type.",
                ),
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)
        rendered = message.replace(r"\n", "\n")
        banner_url = normalize_banner_url(banner.url) if banner else None
        thumb_url = (
            str(self.bot.user.display_avatar.replace(size=128, format="png").url)
            if isinstance(self.bot.user, discord.ClientUser)
            else None
        )

        try:
            view = discord.ui.LayoutView(timeout=None)
            view.add_item(
                build_v2_container(
                    title="<a:10_scroll:1587089120822562827> Container",
                    body=rendered if rendered else "\u200b",
                    banner_url=banner_url,
                    thumbnail_url=thumb_url,
                    guild_id=interaction.guild.id if interaction.guild else None,
                    include_thumbnail=True,
                )
            )
            await target.send(view=view)
        except discord.HTTPException as exc:
            return await interaction.followup.send(
                view=V2ResponseView(
                    title="<a:09_cross_mark:1587089116925796562> Send Failed",
                    body=f"Could not send container: `{exc}`",
                ),
                ephemeral=True,
            )

        await interaction.followup.send(
            view=V2ResponseView(
                title="<a:25_check_mark:1587089169526693969> Container Sent",
                body=f"Posted container in {target.mention}.",
            ),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(SendCog(bot))
