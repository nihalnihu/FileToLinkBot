# (c) adarsh-goel (c) @biisal
import os
from os import getenv, environ
from dotenv import load_dotenv



load_dotenv()
bot_name = "File To Speed Link Bot"
mv_rockers = "https://t.me/TG_BotCreator"
movie_laab = "https://t.me/TG_BotCreatorSupport"

def _parse_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "1", "yes", "on")


class Var(object):
    MULTI_CLIENT = False
    API_ID = int(getenv('API_ID', ''))
    API_HASH = str(getenv('API_HASH', ''))
    BOT_TOKEN = str(getenv('BOT_TOKEN' , ''))
    name = str(getenv('name', 'FileToSpeedLink_Bot'))
    SLEEP_THRESHOLD = int(getenv('SLEEP_THRESHOLD', '60'))
    WORKERS = int(getenv('WORKERS', '4'))
    BIN_CHANNEL = int(getenv('BIN_CHANNEL', '0'))
    NEW_USER_LOG = int(getenv('NEW_USER_LOG') or getenv('BIN_CHANNEL', '0'))
    PORT = int(getenv('PORT', '8080'))
    BIND_ADRESS = str(getenv('WEB_SERVER_BIND_ADDRESS', '0.0.0.0'))
    PING_INTERVAL = int(environ.get("PING_INTERVAL", "1200"))  # 20 minutes
    OWNER_ID = [int(x) for x in os.environ.get("OWNER_ID", "").split() if x.strip()]
    NO_PORT = _parse_bool(getenv('NO_PORT'), False)
    APP_NAME = None
    OWNER_USERNAME = str(getenv('OWNER_USERNAME', ''))
    if 'DYNO' in environ:
        ON_HEROKU = True
        APP_NAME = str(getenv('APP_NAME')) #dont need to fill anything here
    
    else:
        ON_HEROKU = False
    _raw_fqdn = str(getenv('FQDN') or getenv('KOYEB_PUBLIC_DOMAIN') or f'{BIND_ADRESS}:{PORT}') if not ON_HEROKU or getenv('FQDN', '') else APP_NAME+'.herokuapp.com'
    FQDN = _raw_fqdn.strip().removeprefix('https://').removeprefix('http://').rstrip('/')
    HAS_SSL = _parse_bool(getenv('HAS_SSL'), True)
    if HAS_SSL:
        URL = "https://{}/".format(FQDN)
    else:
        URL = "http://{}/".format(FQDN)
    DATABASE_URL = str(getenv('DATABASE_URL', ''))
    UPDATES_CHANNEL = str(getenv('UPDATES_CHANNEL', '')) 
    BANNED_CHANNELS = list(set(int(x) for x in str(getenv("BANNED_CHANNELS", "")).split()))   
    BAN_CHNL = list(set(int(x) for x in str(getenv("BAN_CHNL", "")).split()))   
    BAN_ALERT = str(getenv('BAN_ALERT' , '<b>ʏᴏᴜ ᴀʀᴇ ʙᴀɴɴᴇᴅ ғʀᴏᴍ ᴜsɪɴɢ ᴛʜɪs ʙᴏᴛ. Pʟᴇᴀsᴇ ᴄᴏɴᴛᴀᴄᴛ ᴛʜᴇ ʙᴏᴛ ᴏᴡɴᴇʀ ᴛᴏ ʀᴇsᴏʟᴠᴇ ᴛʜᴇ ɪssᴜᴇ!!</b>'))
    FIREBASE_PROJECT_ID = str(getenv('FIREBASE_PROJECT_ID', ''))
    MRDB_APP_URL = str(getenv('MRDB_APP_URL', ''))
    OWNER_ADMIN_KEY = str(getenv('OWNER_ADMIN_KEY') or 'mrdb-owner-admin').strip() or 'mrdb-owner-admin'
    GEMINI_API_KEY = str(getenv('GEMINI_API_KEY', ''))
    TMDB_API_KEY = str(getenv('TMDB_API_KEY', ''))
    AUTO_AI_RENAME = _parse_bool(getenv('AUTO_AI_RENAME'), True)
