from __future__ import annotations

from .auth import AuthService
from .config import DB_PATH
from .database import Database
from .discovery_service import DiscoveryService
from .downloader import DownloadManager
from .feed_service import FeedService
from .images import ImageCache
from .network import manager as network
from .pixiv_service import PixivService
from .ranking_service import RankingService
from .wallpaper_service import WallpaperService

db = Database(DB_PATH)
auth = AuthService()
pixiv = PixivService(db, auth)
images = ImageCache()
downloads = DownloadManager(db, auth, pixiv)
rankings = RankingService(db, auth)
discovery = DiscoveryService(db, auth)
feed = FeedService(db, auth)
wallpapers = WallpaperService(db)
feed.set_auto_download_handler(downloads.auto_download_works)
desktop = None


from .rotation import Rotation
rotation = Rotation(wallpapers,db)
