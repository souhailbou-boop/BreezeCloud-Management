from typing import Optional
import discord
from discord import app_commands, ui
from discord.ext import commands
import storage
from config import DEFAULT_THUMBNAIL_URL
from ui_components import V2ResponseView, build_v2_container

EMOJI_CHECK = "<a:25_check_mark:1587089169526693969>"
EMOJI_CROSS = "<a:09_cross_mark:1587089116925796562>"


def _normalize_exact_message(raw: str) -> str:
    # Preserve exact spaces, headers, and blank lines entered by the user; support explicit \n escapes.
    return raw.replace("\\n", "\n")


class SendContainerCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    send_group = app_commands.Group(name="send", description="Send formatted messages or containers.")

    @send_group.command(name="container", description="Send a Components V2 container with exact spacing and one footer divider.")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        message="Exact message body (include your own # header, \\n, and blank lines)",
        channel="Target channel (defaults to current channel)",
        banner_url="Optional banner image URL",
    )
    async def send_container(
        self,
        interaction: discord.Interaction,
        message: str,
        channel: Optional[discord.TextChannel] = None,
        banner_url: Optional[str] = None,
    ):
        target = channel or interaction.channel
        if not isinstance(target, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                view=V2ResponseView(f"{EMOJI_CROSS} Invalid Channel", "Pick a text channel.", guild_id=interaction.guild.id),
                ephemeral=True,
            )

        exact_body = _normalize_exact_message(message)
        bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
        thumb_url = (
            str(bot_u.display_avatar.replace(size=128, format="png").url)
            if bot_u
            else DEFAULT_THUMBNAIL_URL
        )

        footer_text = storage.get_footer(interaction.guild.id) if interaction.guild else "Breeze Cloud"

        container = build_v2_container(
            title="",
            body=exact_body,
            banner_url=banner_url,
            thumbnail_url=thumb_url,
            guild_id=interaction.guild.id if interaction.guild else None,
            include_thumbnail=True,
        )

        # Keep only non-footer content items, then add exactly one divider right above the footer.
        non_footer_items = []
        for child in list(getattr(container, "children", [])):
            if isinstance(child, ui.Separator):
                continue
            if isinstance(child, ui.TextDisplay) and getattr(child, "content", "") == footer_text:
                continue
            non_footer_items.append(child)

        container.clear_items()
        for item in non_footer_items:
            container.add_item(item)
        container.add_item(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        container.add_item(ui.TextDisplay(footer_text))

        view = ui.LayoutView(timeout=None)
        view.add_item(container)

        await target.send(view=view)
        await interaction.response.send_message(
            view=V2ResponseView(
                f"{EMOJI_CHECK} Container Sent",
                f"Sent container to {target.mention}.",
                guild_id=interaction.guild.id if interaction.guild else None,
            ),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(SendContainerCog(bot))
