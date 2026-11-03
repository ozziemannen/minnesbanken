#!/usr/bin/env python3
"""Creates an invisible Xcursor theme so neither cage nor Chromium shows a mouse pointer."""
import os
import struct
import sys

NAMES = ["left_ptr", "default", "arrow", "top_left_arrow", "text", "xterm", "pointer", "hand1", "hand2", "wait",
         "watch", "progress", "left_ptr_watch", "crosshair", "grab", "grabbing", "move", "not-allowed", "help",
         "col-resize", "row-resize", "all-scroll", "context-menu", "cell", "vertical-text", "alias", "copy", "no-drop"]


def xcursor(size=24) -> bytes:
    w = h = 1
    image = struct.pack("<9I", 36, 0xFFFD0002, size, 1, w, h, 0, 0, 0) + b"\x00\x00\x00\x00"
    header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1)
    toc = struct.pack("<III", 0xFFFD0002, size, 16 + 12)
    return header + toc + image


def main(root):
    theme = os.path.join(root, "transparent")
    cursors = os.path.join(theme, "cursors")
    os.makedirs(cursors, exist_ok=True)
    with open(os.path.join(theme, "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=transparent\nComment=Osynlig muspekare\n")
    with open(os.path.join(cursors, "left_ptr"), "wb") as f:
        f.write(xcursor())
    for name in NAMES[1:]:
        link = os.path.join(cursors, name)
        if not os.path.lexists(link):
            os.symlink("left_ptr", link)
    # cage/wlroots ignores XCURSOR_THEME and always loads the theme named "default"
    default = os.path.join(root, "default")
    if not os.path.lexists(default):
        os.symlink("transparent", default)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/opt/mediaspelare/cursors")
