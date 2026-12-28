import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DATA_FILE = os.path.join(DATA_DIR, "database.json")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
WELCOMER_CARD_PATH = os.path.join(ASSETS_DIR, "welcomer_card.jpg")

FOOTER_TEXT = "-# Breeze Cloud™"
DEFAULT_THUMBNAIL_URL = os.getenv(
    "BOT_THUMBNAIL_URL",
    "https://cdn.discordapp.com/emojis/1587089157946216568.gif?size=128&quality=lossless",
)
