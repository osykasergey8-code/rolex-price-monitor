"""
Example configuration - copy to config.py and customize for client
"""

# Models to track
TARGETS = [
    "Rolex Submariner Date 126610LN",
    "Rolex Daytona 116500LN Panda",
    "Rolex GMT-Master II 126710BLRO Pepsi",
    "Rolex Datejust 41 126334",
]

# Scraper behavior
DELAY_MIN = 2.0
DELAY_MAX = 5.0
REQUEST_TIMEOUT = 15

# Storage
DB_PATH = "data/prices.db"
EXPORT_DIR = "data/exports"
LOG_DIR = "logs"

# Future premium features
# TELEGRAM_BOT_TOKEN = ""
# TELEGRAM_CHAT_ID = ""
# CURRENCY_TARGET = "USD" # for normalization
# USE_PROXY = False
# PROXY_LIST = []
