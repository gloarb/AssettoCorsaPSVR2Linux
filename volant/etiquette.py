"""Builds the label to stick on the wheel hub: ArUco 4x4 marker no. 0, 40 mm wide, A4 page to print at 100 %."""
import sys
import cv2
import numpy as np
from PIL import Image, ImageDraw

PPP = 600
MM = PPP / 25.4


def page(cote_mm=40, marge_mm=5):
    cote = round(cote_mm * MM); marge = round(marge_mm * MM)
    tag = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, cote)
    a4 = Image.new("L", (round(210 * MM), round(297 * MM)), 255)
    d = ImageDraw.Draw(a4)
    for k in range(2):                                                 # two copies, just in case
        x, y = round(30 * MM), round((30 + k * 70) * MM)
        a4.paste(Image.fromarray(tag), (x + marge, y + marge))
        d.rectangle([x, y, x + cote + 2 * marge, y + cote + 2 * marge], outline=150, width=2)   # cutting line
    d.text((round(30 * MM), round(180 * MM)), "Print at 100 % (no scaling), matte paper. Cut along the grey line.\n"
           "The black square must measure 40 mm. Stick it flat on the centre of the wheel.", fill=0, font_size=60)
    return a4


if __name__ == "__main__":
    sortie = sys.argv[1] if len(sys.argv) > 1 else "etiquette-volant.pdf"
    page().save(sortie, resolution=PPP)
    print(sortie)
