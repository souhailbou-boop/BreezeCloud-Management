from typing import List, Optional
import discord
from discord import ui
from discord.utils import MISSING
from config import DEFAULT_THUMBNAIL_URL, FOOTER_TEXT
import storage


def normalize_banner_url(url: Optional[str]) -> Optional[str]:
    """Preserve GIF animation for Discord CDN / media proxy URLs."""
    if not url:
        return None
    cleaned = url.strip()
    if not (
        cleaned.startswith("http://")
        or cleaned.startswith("https://")
        or cleaned.startswith("attachment://")
    ):
        return None
    if ".gif" in cleaned.lower():
        cleaned = cleaned.replace("&format=webp", "").replace("?format=webp&", "?")
        cleaned = cleaned.replace("?format=webp", "")
        cleaned = cleaned.replace("&format=png", "").replace("?format=png&", "?")
        cleaned = cleaned.replace("?format=png", "")
    return cleaned


def build_v2_container(
    title: str,
    body: str,
    banner_url: Optional[str] = None,
    thumbnail_url: Optional[str] = None,
    action_rows: Optional[List[ui.ActionRow]] = None,
    accent_color: Optional[int] = None,
    footer_text: Optional[str] = None,
    guild_id: Optional[int] = None,
    include_thumbnail: bool = True,
) -> ui.Container:
    """
    Components V2 Visual Structure:
    1. Header (with optional Section thumbnail) + Top Divider
    2. Main Content: TextDisplay
    3. Divider + Banner (underneath divider)
    4. Interactive Components (ActionRow(s): select menu / buttons)
    5. Footer Subtext (underneath select menu / buttons)
    """
    children: List[ui.Item] = []

    resolved_thumb = normalize_banner_url(thumbnail_url) if thumbnail_url else normalize_banner_url(DEFAULT_THUMBNAIL_URL)
    if title and title.strip():
        header_display = ui.TextDisplay(f"## {title}")
        if include_thumbnail and resolved_thumb:
            try:
                thumb_item = ui.Thumbnail(media=resolved_thumb)
                children.append(ui.Section(header_display, accessory=thumb_item))
            except Exception:
                children.append(header_display)
        else:
            children.append(header_display)
        children.append(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
    elif include_thumbnail and resolved_thumb:
        try:
            children.append(ui.Section(ui.TextDisplay("​"), accessory=ui.Thumbnail(media=resolved_thumb)))
        except Exception:
            pass

    children.append(ui.TextDisplay(body if body else "​"))
    children.append(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))

    safe_banner = normalize_banner_url(banner_url)
    if safe_banner:
        children.append(ui.MediaGallery(discord.MediaGalleryItem(media=safe_banner)))

    if action_rows:
        children.extend(action_rows)

    resolved_footer = footer_text or (storage.get_footer(guild_id) if guild_id else FOOTER_TEXT)
    children.append(ui.TextDisplay(resolved_footer))

    return ui.Container(*children, accent_color=accent_color if accent_color is not None else MISSING)


class V2ResponseView(ui.LayoutView):
    """Simple reusable timeout=None Components V2 LayoutView with response thumbnail."""

    def __init__(
        self,
        title: str,
        body: str,
        banner_url: Optional[str] = None,
        thumbnail_url: Optional[str] = None,
        action_rows: Optional[List[ui.ActionRow]] = None,
        accent_color: Optional[int] = None,
        footer_text: Optional[str] = None,
        guild_id: Optional[int] = None,
        include_thumbnail: bool = True,
    ):
        super().__init__(timeout=None)
        self.add_item(
            build_v2_container(
                title=title,
                body=body,
                banner_url=banner_url,
                thumbnail_url=thumbnail_url,
                action_rows=action_rows,
                accent_color=accent_color,
                footer_text=footer_text,
                guild_id=guild_id,
                include_thumbnail=include_thumbnail,
            )
        )
