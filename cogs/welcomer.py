from io import BytesIO
import os
from typing import Optional
import aiohttp
import discord
from discord import app_commands, ui
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFont
import storage
from config import DEFAULT_THUMBNAIL_URL, WELCOMER_CARD_PATH
from ui_components import V2ResponseView, build_v2_container

EMOJI_CHECK = "<a:25_check_mark:1587089169526693969>"
EMOJI_CROSS = "<a:09_cross_mark:1587089116925796562>"
EMOJI_SCROLL = "<a:10_scroll:1587089120822562827>"
EMOJI_SPARKLES = "<a:19_sparkles:1587089151088660552>"


def _ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def format_greet_message(template: str, member: discord.Member) -> str:
    guild = member.guild
    created_ts = int(member.created_at.timestamp()) if member.created_at else 0
    joined_ts = int(member.joined_at.timestamp()) if member.joined_at else created_ts
    member_count = guild.member_count or 1

    replacements = {
        "{@user}": member.mention,
        "{user}": member.mention,
        "{booster}": member.mention,
        "{username}": member.name,
        "{booster_name}": member.name,
        "{display_name}": member.display_name,
        "{booster_display}": member.display_name,
        "{userid}": str(member.id),
        "{booster_id}": str(member.id),
        "{user_avatar}": member.display_avatar.url,
        "{booster_avatar}": member.display_avatar.url,
        "{server}": guild.name,
        "{server_icon}": guild.icon.url if guild.icon else "",
        "{membercount}": str(member_count),
        "{membercount_ordinal}": _ordinal(member_count),
        "{boost_count}": str(guild.premium_subscription_count or 0),
        "{boost_tier}": str(guild.premium_tier or 0),
        "{created_at}": f"<t:{created_ts}:R>",
        "{joined_at}": f"<t:{joined_ts}:R>",
    }
    text = template.replace("\\n", "\n")
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text


async def _fetch_avatar_bytes(member: discord.Member) -> Optional[bytes]:
    url = str(member.display_avatar.replace(size=256, format="png").url)
    timeout = aiohttp.ClientTimeout(total=4, sock_connect=3)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status == 200:
                    return await resp.read()
    except Exception as exc:
        print(f"[welcomer] avatar fetch failed: {exc}")
    return None


def _compose_welcomer_card_bytes(member: discord.Member, avatar_bytes: Optional[bytes]) -> Optional[bytes]:
    if not os.path.exists(WELCOMER_CARD_PATH):
        print(f"[welcomer] card missing at {WELCOMER_CARD_PATH}")
        return None
    try:
        base = Image.open(WELCOMER_CARD_PATH).convert("RGBA").resize((920, 400), Image.Resampling.LANCZOS)
        w, h = base.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        draw.rounded_rectangle((w // 2 - 360, 32, w // 2 + 360, h - 32), radius=24, fill=(18, 17, 26, 125))

        r = 76
        cx, cy = w // 2, 150
        draw.ellipse((cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8), fill=(195, 130, 255, 225))

        if avatar_bytes:
            av = Image.open(BytesIO(avatar_bytes)).convert("RGBA").resize((r * 2, r * 2), Image.Resampling.LANCZOS)
            mask = Image.new("L", (r * 2, r * 2), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, r * 2, r * 2), fill=255)
            overlay.paste(av, (cx - r, cy - r), mask)
        else:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(88, 101, 242, 255))

        card_text = f"Welcome to the {member.guild.name}, @{member.display_name}!"
        font_size = 34
        font = None
        for fp in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ):
            if os.path.exists(fp):
                while font_size >= 18:
                    f_try = ImageFont.truetype(fp, font_size)
                    bbox = draw.textbbox((0, 0), card_text, font=f_try)
                    if (bbox[2] - bbox[0]) <= (w - 140):
                        font = f_try
                        break
                    font_size -= 2
                break
        if font is None:
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), card_text, font=font)
        tw, _ = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = (w - tw) // 2
        ty = cy + r + 26
        draw.text((tx, ty), card_text, font=font, fill=(255, 255, 255, 255))

        out = BytesIO()
        Image.alpha_composite(base, overlay).convert("RGB").save(out, format="JPEG", quality=90)
        out.seek(0)
        return out.getvalue()
    except Exception as exc:
        print(f"[welcomer] card compose failed: {exc}")
        return None


def _bot_thumb_url(bot_user: Optional[discord.ClientUser]) -> str:
    if bot_user:
        try:
            return str(bot_user.display_avatar.replace(size=128, format="png").url)
        except Exception:
            pass
    return DEFAULT_THUMBNAIL_URL


def _member_thumb_url(member: discord.Member, bot_user: Optional[discord.ClientUser]) -> str:
    try:
        return str(member.display_avatar.replace(size=128, format="png").url)
    except Exception:
        return _bot_thumb_url(bot_user)


def _resolve_welcomer_card_path() -> Optional[str]:
    candidates = [
        WELCOMER_CARD_PATH,
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "welcomer_card.jpg"),
        "assets/welcomer_card.jpg",
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


async def _build_welcomer_card_file(member: discord.Member) -> Optional[discord.File]:
    resolved = _resolve_welcomer_card_path()
    avatar_bytes = await _fetch_avatar_bytes(member)
    card_bytes: Optional[bytes] = None
    if resolved:
        try:
            base = Image.open(resolved).convert("RGBA").resize((920, 400), Image.Resampling.LANCZOS)
            w, h = base.size
            overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            draw.rounded_rectangle((w // 2 - 360, 32, w // 2 + 360, h - 32), radius=24, fill=(18, 17, 26, 125))
            r = 76
            cx, cy = w // 2, 150
            draw.ellipse((cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8), fill=(195, 130, 255, 225))
            if avatar_bytes:
                av = Image.open(BytesIO(avatar_bytes)).convert("RGBA").resize((r * 2, r * 2), Image.Resampling.LANCZOS)
                mask = Image.new("L", (r * 2, r * 2), 0)
                ImageDraw.Draw(mask).ellipse((0, 0, r * 2, r * 2), fill=255)
                overlay.paste(av, (cx - r, cy - r), mask)
            else:
                draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(88, 101, 242, 255))
            card_text = f"Welcome to the {member.guild.name}, @{member.display_name}!"
            font_size = 34
            font = None
            for fp in (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
            ):
                if os.path.exists(fp):
                    while font_size >= 18:
                        f_try = ImageFont.truetype(fp, font_size)
                        bbox = draw.textbbox((0, 0), card_text, font=f_try)
                        if (bbox[2] - bbox[0]) <= (w - 140):
                            font = f_try
                            break
                        font_size -= 2
                    break
            if font is None:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), card_text, font=font)
            tw, _ = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(((w - tw) // 2, cy + r + 26), card_text, font=font, fill=(255, 255, 255, 255))
            out = BytesIO()
            Image.alpha_composite(base, overlay).convert("RGB").save(out, format="JPEG", quality=90)
            out.seek(0)
            card_bytes = out.getvalue()
        except Exception as exc:
            print(f"[welcomer] resolved card compose failed: {exc}")
    if card_bytes:
        return discord.File(BytesIO(card_bytes), filename="welcomer_card.jpg")
    if resolved:
        return discord.File(resolved, filename="welcomer_card.jpg")
    return None


def _build_welcomer_view(
    rendered: str,
    member: discord.Member,
    guild_id: int,
    bot_user: Optional[discord.ClientUser] = None,
    use_member_icon: bool = True,
) -> ui.LayoutView:
    thumb_url = _member_thumb_url(member, bot_user) if use_member_icon else _bot_thumb_url(bot_user)
    view = ui.LayoutView(timeout=None)
    view.add_item(
        build_v2_container(
            title=f"{EMOJI_SPARKLES} Welcome to {member.guild.name}!",
            body=rendered,
            banner_url=None,
            thumbnail_url=thumb_url,
            guild_id=guild_id,
            include_thumbnail=True,
        )
    )
    return view


def _build_bot_icon_container_view(
    title: str,
    body: str,
    guild_id: int,
    bot_user: Optional[discord.ClientUser] = None,
) -> ui.LayoutView:
    view = ui.LayoutView(timeout=None)
    view.add_item(
        build_v2_container(
            title=title,
            body=body,
            banner_url=None,
            thumbnail_url=_bot_thumb_url(bot_user),
            guild_id=guild_id,
            include_thumbnail=True,
        )
    )
    return view


async def _send_welcomer_to_channel(
    channel: discord.abc.Messageable,
    rendered: str,
    member: discord.Member,
    guild_id: int,
    bot_user: Optional[discord.ClientUser],
) -> None:
    card_file = await _build_welcomer_card_file(member)
    view = _build_welcomer_view(rendered, member, guild_id, bot_user, use_member_icon=True)
    if card_file:
        try:
            # Attach card file directly with V2 container view so Discord renders both the card and container.
            await channel.send(file=card_file, view=view)
            return
        except Exception as exc:
            print(f"[welcomer] channel send with card file failed: {exc}")
            try:
                card_file.reset(seek=0)
                await channel.send(file=card_file)
            except Exception as exc2:
                print(f"[welcomer] standalone card upload failed: {exc2}")
    await channel.send(view=view)


VARIABLES_HELP = (
    "**Available Variables:**\n"
    "`{@user}` `{user}` `{booster}` `{username}` `{booster_name}` `{display_name}` `{booster_display}`\n"
    "`{userid}` `{booster_id}` `{user_avatar}` `{booster_avatar}`\n"
    "`{server}` `{server_icon}` `{membercount}` `{membercount_ordinal}`\n"
    "`{boost_count}` `{boost_tier}` `{created_at}` `{joined_at}`"
)


class GreetEditModal(ui.Modal):
    def __init__(self, target: str, current_msg: str, bot_user: Optional[discord.ClientUser] = None):
        super().__init__(title=f"Edit {'Welcome' if target == 'welcomer' else 'Boost Greet'} Message")
        self.target = target
        self.bot_user = bot_user
        self.msg_input = ui.TextInput(
            label="Message Template",
            default=current_msg,
            placeholder="Use {@user}, {server}, {membercount_ordinal}, etc.",
            style=discord.TextStyle.paragraph,
            max_length=2000,
            required=True,
        )
        self.add_item(self.msg_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            gdata = storage.get_guild(interaction.guild.id)
            gdata[self.target]["message"] = self.msg_input.value.strip()
            if self.target == "welcomer":
                gdata["welcomer"]["banner_url"] = None
            storage.update_guild(interaction.guild.id, gdata)

            preview = format_greet_message(gdata[self.target]["message"], interaction.user)
            bot_u = self.bot_user or (interaction.client.user if isinstance(interaction.client.user, discord.ClientUser) else None)
            if self.target == "welcomer" and isinstance(interaction.user, discord.Member):
                card_file = await _build_welcomer_card_file(interaction.user)
                view = _build_welcomer_view(preview, interaction.user, interaction.guild.id, bot_u, use_member_icon=True)
                if card_file:
                    await interaction.followup.send(file=card_file, view=view, ephemeral=True)
                else:
                    await interaction.followup.send(view=view, ephemeral=True)
                return
            await interaction.followup.send(
                view=_build_bot_icon_container_view(
                    title=f"{EMOJI_CHECK} {'Welcome' if self.target == 'welcomer' else 'Boost Greet'} Message Saved",
                    body=f"**Live Preview:**\n{preview}\n\n{VARIABLES_HELP}",
                    guild_id=interaction.guild.id,
                    bot_user=bot_u,
                ),
                ephemeral=True,
            )
        except Exception as exc:
            print(f"[welcomer] GreetEditModal failed: {exc}")
            await interaction.followup.send(
                view=V2ResponseView(f"{EMOJI_CROSS} Error", f"Failed to save message: `{exc}`", guild_id=interaction.guild.id),
                ephemeral=True,
            )


class GreetEditorView(ui.LayoutView):
    def __init__(self, bot_user: Optional[discord.ClientUser] = None):
        super().__init__(timeout=None)
        self.bot_user = bot_user
        edit_welcome = ui.Button(label="Edit Welcome Message", style=discord.ButtonStyle.primary, custom_id="breeze:greet:edit_welcome")
        edit_boost = ui.Button(label="Edit Boost Greet Message", style=discord.ButtonStyle.primary, custom_id="breeze:greet:edit_boost")
        test_welcome = ui.Button(label="Test Welcome Preview", style=discord.ButtonStyle.secondary, custom_id="breeze:greet:test_welcome")
        test_boost = ui.Button(label="Test Boost Preview", style=discord.ButtonStyle.secondary, custom_id="breeze:greet:test_boost")

        edit_welcome.callback = self._edit_welcome
        edit_boost.callback = self._edit_boost
        test_welcome.callback = self._test_welcome
        test_boost.callback = self._test_boost

        self.add_item(
            build_v2_container(
                title=f"{EMOJI_SCROLL} Greet Message Editor",
                body=f"Use the buttons below to edit or preview your Welcome and Boost Greet messages.\n\n{VARIABLES_HELP}",
                thumbnail_url=_bot_thumb_url(bot_user),
                include_thumbnail=True,
                action_rows=[ui.ActionRow(edit_welcome, edit_boost, test_welcome, test_boost)],
            )
        )

    async def _edit_welcome(self, interaction: discord.Interaction):
        cfg = storage.get_guild(interaction.guild.id)["welcomer"]
        bot_u = self.bot_user or (interaction.client.user if isinstance(interaction.client.user, discord.ClientUser) else None)
        await interaction.response.send_modal(GreetEditModal("welcomer", cfg["message"], bot_u))

    async def _edit_boost(self, interaction: discord.Interaction):
        cfg = storage.get_guild(interaction.guild.id)["boostgreet"]
        bot_u = self.bot_user or (interaction.client.user if isinstance(interaction.client.user, discord.ClientUser) else None)
        await interaction.response.send_modal(GreetEditModal("boostgreet", cfg["message"], bot_u))

    async def _test_welcome(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            cfg = storage.get_guild(interaction.guild.id)["welcomer"]
            rendered = format_greet_message(cfg["message"], interaction.user)
            bot_u = self.bot_user or (interaction.client.user if isinstance(interaction.client.user, discord.ClientUser) else None)
            if isinstance(interaction.user, discord.Member):
                card_file = await _build_welcomer_card_file(interaction.user)
                view = _build_welcomer_view(rendered, interaction.user, interaction.guild.id, bot_u, use_member_icon=True)
                if card_file:
                    await interaction.followup.send(file=card_file, view=view, ephemeral=True)
                else:
                    await interaction.followup.send(view=view, ephemeral=True)
                return
            await interaction.followup.send(
                view=_build_bot_icon_container_view(f"{EMOJI_SPARKLES} Welcome Preview", rendered, interaction.guild.id, bot_u),
                ephemeral=True,
            )
        except Exception as exc:
            print(f"[welcomer] _test_welcome failed: {exc}")
            await interaction.followup.send(
                view=V2ResponseView(f"{EMOJI_CROSS} Error", f"Preview failed: `{exc}`", guild_id=interaction.guild.id),
                ephemeral=True,
            )

    async def _test_boost(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        cfg = storage.get_guild(interaction.guild.id)["boostgreet"]
        rendered = format_greet_message(cfg["message"], interaction.user)
        bot_u = self.bot_user or (interaction.client.user if isinstance(interaction.client.user, discord.ClientUser) else None)
        await interaction.followup.send(
            view=_build_bot_icon_container_view(f"{EMOJI_SPARKLES} Boost Preview", rendered, interaction.guild.id, bot_u),
            ephemeral=True,
        )


class WelcomerCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="welcomer", description="Configure the server welcome message.")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(message="Custom welcome message (supports variables and \\n)", channel="Target channel")
    async def welcomer(
        self,
        interaction: discord.Interaction,
        message: str,
        channel: discord.TextChannel,
    ):
        await interaction.response.defer(ephemeral=True)
        try:
            gdata = storage.get_guild(interaction.guild.id)
            gdata["welcomer"]["message"] = message
            gdata["welcomer"]["channel_id"] = channel.id
            gdata["welcomer"]["banner_url"] = None
            storage.update_guild(interaction.guild.id, gdata)

            preview = format_greet_message(message, interaction.user)
            bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
            view = _build_bot_icon_container_view(
                title=f"{EMOJI_CHECK} Welcomer Configured",
                body=f"**Channel:** {channel.mention}\n\n**Preview:**\n{preview}",
                guild_id=interaction.guild.id,
                bot_user=bot_u,
            )
            await interaction.followup.send(view=view, ephemeral=True)
        except Exception as exc:
            print(f"[welcomer] /welcomer failed: {exc}")
            await interaction.followup.send(
                view=V2ResponseView(f"{EMOJI_CROSS} Error", f"Failed to configure welcomer: `{exc}`", guild_id=interaction.guild.id),
                ephemeral=True,
            )

    @app_commands.command(name="boostgreet", description="Configure the server boost thank-you message.")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(message="Custom boost message (supports variables and \\n)", channel="Target channel")
    async def boostgreet(
        self,
        interaction: discord.Interaction,
        message: str,
        channel: discord.TextChannel,
    ):
        gdata = storage.get_guild(interaction.guild.id)
        gdata["boostgreet"]["message"] = message
        gdata["boostgreet"]["channel_id"] = channel.id
        storage.update_guild(interaction.guild.id, gdata)

        preview = format_greet_message(message, interaction.user)
        bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
        await interaction.response.send_message(
            view=_build_bot_icon_container_view(
                title=f"{EMOJI_SPARKLES} Boost Greet Configured",
                body=f"**Channel:** {channel.mention}\n\n**Preview:**\n{preview}",
                guild_id=interaction.guild.id,
                bot_user=bot_u,
            ),
            ephemeral=True,
        )

    @app_commands.command(name="greetmsg", description="Open the interactive Greet Message Editor.")
    @app_commands.default_permissions(administrator=True)
    async def greetmsg(self, interaction: discord.Interaction):
        bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
        await interaction.response.send_message(view=GreetEditorView(bot_u), ephemeral=True)

    @app_commands.command(name="testgreet", description="Send a live test welcome message to the configured channel (or here).")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(channel="Optional target channel override")
    async def testgreet(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        await interaction.response.defer(ephemeral=True)
        try:
            cfg = storage.get_guild(interaction.guild.id)["welcomer"]
            target_id = channel.id if channel else cfg.get("channel_id")
            target_channel = interaction.guild.get_channel(int(target_id)) if target_id else interaction.channel
            if not isinstance(target_channel, (discord.TextChannel, discord.Thread)):
                return await interaction.followup.send(
                    view=V2ResponseView(f"{EMOJI_CROSS} No Channel", "Set a welcomer channel first or pick one.", guild_id=interaction.guild.id),
                    ephemeral=True,
                )
            rendered = format_greet_message(cfg["message"], interaction.user)
            bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
            await _send_welcomer_to_channel(target_channel, rendered, interaction.user, interaction.guild.id, bot_u)
            await interaction.followup.send(
                view=_build_bot_icon_container_view(
                    f"{EMOJI_CHECK} Test Sent",
                    f"Sent test welcome message to {target_channel.mention}.",
                    guild_id=interaction.guild.id,
                    bot_user=bot_u,
                ),
                ephemeral=True,
            )
        except Exception as exc:
            print(f"[welcomer] /testgreet failed: {exc}")
            await interaction.followup.send(
                view=V2ResponseView(f"{EMOJI_CROSS} Error", f"Test greet failed: `{exc}`", guild_id=interaction.guild.id),
                ephemeral=True,
            )

    @app_commands.command(name="testboostgreet", description="Send a live test boost greet message to the configured channel (or here).")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(channel="Optional target channel override")
    async def testboostgreet(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None):
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return
        cfg = storage.get_guild(interaction.guild.id)["boostgreet"]
        target_id = channel.id if channel else cfg.get("channel_id")
        target_channel = interaction.guild.get_channel(int(target_id)) if target_id else interaction.channel
        if not isinstance(target_channel, (discord.TextChannel, discord.Thread)):
            return await interaction.response.send_message(
                view=V2ResponseView(f"{EMOJI_CROSS} No Channel", "Set a boost greet channel first or pick one.", guild_id=interaction.guild.id),
                ephemeral=True,
            )
        rendered = format_greet_message(cfg["message"], interaction.user)
        bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
        await target_channel.send(
            view=_build_bot_icon_container_view(
                f"{EMOJI_SPARKLES} New Server Boost!",
                rendered,
                guild_id=interaction.guild.id,
                bot_user=bot_u,
            )
        )
        await interaction.response.send_message(
            view=_build_bot_icon_container_view(
                f"{EMOJI_CHECK} Test Sent",
                f"Sent test boost greet to {target_channel.mention}.",
                guild_id=interaction.guild.id,
                bot_user=bot_u,
            ),
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = storage.get_guild(member.guild.id)["welcomer"]
        cid = cfg.get("channel_id")
        if not cid:
            return
        channel = member.guild.get_channel(int(cid))
        if isinstance(channel, discord.TextChannel):
            rendered = format_greet_message(cfg["message"], member)
            bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
            await _send_welcomer_to_channel(channel, rendered, member, member.guild.id, bot_u)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            await self._send_boost_greet(after)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.guild and message.type == discord.MessageType.premium_guild_subscription:
            if isinstance(message.author, discord.Member):
                await self._send_boost_greet(message.author)

    async def _send_boost_greet(self, member: discord.Member):
        cfg = storage.get_guild(member.guild.id)["boostgreet"]
        cid = cfg.get("channel_id")
        if not cid:
            return
        channel = member.guild.get_channel(int(cid))
        if isinstance(channel, discord.TextChannel):
            rendered = format_greet_message(cfg["message"], member)
            bot_u = self.bot.user if isinstance(self.bot.user, discord.ClientUser) else None
            await channel.send(
                view=_build_bot_icon_container_view(
                    f"{EMOJI_SPARKLES} New Server Boost!",
                    rendered,
                    guild_id=member.guild.id,
                    bot_user=bot_u,
                )
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(WelcomerCog(bot))
