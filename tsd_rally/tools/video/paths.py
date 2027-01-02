"""Where the video scripts find things. The scripts live here; everything they make or download goes in the work
folder (VIDEO_WORK, default tools/video/work/, which git ignores). The road map is the app's (RALLY_ROAD_MAP)."""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
APP = HERE.parent.parent                                     # tsd_rally/
WORK = pathlib.Path(os.environ.get("VIDEO_WORK", HERE / "work"))
ROAD_MAP = os.environ.get("RALLY_ROAD_MAP", str(APP / "instance" / "maps" / "norcal.sqlite"))
PORT = int(os.environ.get("VIDEO_PORT", "5077"))
WORK.mkdir(parents=True, exist_ok=True)
