"""Build Kitty's color font from AI Symbols v3.5 and Devicon's GitHub Copilot SVG."""

import hashlib
import sys
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

import pathops
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.C_O_L_R_ import LayerRecord
from fontTools.ttLib.tables.C_P_A_L_ import Color


def add_glyph(font, name, path):
    pen = TTGlyphPen(None)
    path.draw(Cu2QuPen(pen, 1))
    font["glyf"][name] = pen.glyph()
    codex = font.getBestCmap()[0xE021]
    advance, _ = font["hmtx"][codex]
    font["hmtx"][name] = (advance, round(path.bounds[0]))


def add_copilot(font, svg):
    if hashlib.sha256(svg).hexdigest() != "1ece66eed3345051dde247bfebf426e4f7111f23ccf0df7d65e0e5af519e99e8":
        sys.exit("Expected Devicon githubcopilot-original.svg from the README")
    # Fit the pinned 128-unit artwork to the same 2048-unit square as Codex.
    icon = pathops.Path()
    root = ElementTree.fromstring(svg)
    parse_path(root.find("path").get("d"), TransformPen(icon.getPen(), (16, 0, 0, -16, 0, 1734)))
    icon.simplify()
    add_glyph(font, "copilot", icon)

    # COLR v0 uses solid fills. Overlap the gradient steps to avoid hairline gaps.
    layers = []
    palette = font["CPAL"]
    start, end = [bytes.fromhex(stop.get("stop-color")[1:]) for stop in root.iter("stop")]
    for i in range(20):
        clip = pathops.Path()
        parse_path(f"M-10 {1555 - 84 * i} H2060 V-200 H-10 Z", clip.getPen())
        name = f"copilot.layer{i}"
        add_glyph(font, name, pathops.op(icon, clip, pathops.PathOp.INTERSECTION))
        rgb = [round(a + (b - a) * i / 19) for a, b in zip(start, end)]
        layers.append(LayerRecord(name, palette.numPaletteEntries))
        for colors in palette.palettes:
            colors.append(Color.fromRGBA(*rgb, 255))
        palette.numPaletteEntries += 1
    font["COLR"].ColorLayers["copilot"] = layers


source = Path(sys.argv[1])
data = source.read_bytes()
if hashlib.sha256(data).hexdigest() != "eaa485a7173fb81d4a5c627d9264ec7ff964551ec24e2a74f8e3bec41a8e5993":
    sys.exit("Expected AISymbols-Regular.ttf from AI Symbols v3.5")

font = TTFont(BytesIO(data), recalcTimestamp=False)
add_copilot(font, source.with_name("githubcopilot-original.svg").read_bytes())
# Kitty only renders color layers for emoji presentation.
for table in font["cmap"].tables:
    if table.isUnicode():
        table.cmap[0x2651] = "copilot"
        table.cmap[0x2652] = table.cmap[0xE011]  # Antigravity
        table.cmap[0x2653] = table.cmap[0xE021]  # Codex

for record in font["name"].names:
    if record.nameID in (1, 3, 4, 6):
        name = record.toUnicode().replace("AI Symbols", "Herdr Color Icons").replace("AISymbols", "HerdrColorIcons")
        record.string = name.encode(record.getEncoding())

for code in (0x2651, 0x2652, 0x2653):
    assert font.getBestCmap()[code] in font["COLR"].ColorLayers
with source.with_name("HerdrColorIcons-Regular.ttf").open("xb") as output:
    font.save(output)
