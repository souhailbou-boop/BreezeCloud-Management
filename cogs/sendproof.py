import discord
from discord import app_commands
from discord.ext import commands
from ui_components import V2ResponseView, build_v2_container, normalize_banner_url

SPARKLES_EMOJI = "<a:19_sparkles:1587089151088660552>"


class SendProofCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="sendproof",
        description="Send a proof message with an image underneath.",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.describe(
        message="Proof message text (supports \n)",
        image="Proof image attachment",
    )
    async def sendproof(
        self,
        interaction: discord.Interaction,
        message: str,
        image: discord.Attachment,
    ):
        target = interaction.channel
        if not isinstance(target, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                view=V2ResponseView(
                    title="<a:09_cross_mark:1587089116925796562> Invalid Channel",
                    body="Cannot send a proof in this channel type.",
                ),
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)
        rendered = message.replace(r"\n", "\n")
        image_url = normalize_banner_url(image.url)
        thumb_url = (
            str(self.bot.user.display_avatar.replace(size=128, format="png").url)
            if isinstance(self.bot.user, discord.ClientUser)
            else None
        )

        try:
            view = discord.ui.LayoutView(timeout=None)
            view.add_item(
                build_v2_container(
                    title=f"{SPARKLES_EMOJI} Proof",
                    body=rendered,
                    banner_url=image_url,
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
                    body=f"Could not send proof: `{exc}`",
                ),
                ephemeral=True,
            )

        await interaction.followup.send(
            view=V2ResponseView(
                title=f"{SPARKLES_EMOJI} Proof Sent",
                body=f"Posted proof in {target.mention}.",
            ),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(SendProofCog(bot))
