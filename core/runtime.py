"""Locate Blender without fixing every workstation to one installation."""
import os
import shutil

BLENDER = (os.environ.get("BLENDER_BIN") or shutil.which("blender")
           or "/Applications/Blender.app/Contents/MacOS/Blender")
