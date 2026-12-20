"""Prepara le immagini della guida alla chiave TMDb: copre i dati personali (nome utente,
email, chiave) e cerchia in oro dove cliccare.

    python tools/guide_images.py <cartella con le foto originali>

Le foto originali NON vanno nel progetto (contengono dati personali): si tengono fuori e
qui escono solo le versioni coperte, in docs/guida_chiave/."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / "docs" / "guida_chiave"
GOLD = (233, 180, 76)
USER = (64, 52, 300, 96)          # il nome utente nella fascia blu in alto

# per ogni foto: zone da coprire e zone da evidenziare (numero, riquadro)
SHOTS = {
    "01_registrati.jpg": {"hide": [], "mark": [(1, (300, 166, 714, 216)), (2, (300, 276, 714, 326))]},
    "02_menu.jpg": {"hide": [], "mark": [(1, (588, 6, 616, 36)), (2, (546, 222, 662, 245))]},
    "03_impostazioni.jpg": {"hide": [USER], "mark": [(1, (28, 404, 200, 430))]},
    "04_api.jpg": {"hide": [USER], "mark": [(1, (280, 146, 330, 166))]},
    "05_uso_personale.jpg": {"hide": [USER], "mark": [(1, (236, 286, 638, 328))]},
    "06_conferma.jpg": {"hide": [USER], "mark": [(1, (114, 274, 136, 296)), (2, (344, 354, 571, 383))]},
    "07_modulo_app.jpg": {"hide": [USER], "mark": [(1, (234, 238, 433, 282)), (2, (442, 238, 640, 282)),
                                                  (3, (234, 358, 640, 460))]},
    "08_modulo_contatti.jpg": {"hide": [(236, 266, 432, 296)], "mark": [(1, (226, 196, 646, 456))]},
    "09_modulo_invio.jpg": {"hide": [(0, 268, 160, 304)], "mark": [(1, (230, 50, 600, 72)),
                                                                   (2, (285, 95, 352, 124))]},
    "10_chiave.jpg": {"hide": [(236, 248, 640, 316), (236, 392, 640, 420)],
                      "mark": [(1, (226, 212, 648, 322)), (2, (226, 356, 648, 424))]},
}


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def prepare(raw_dir: Path) -> list[Path]:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for name, spec in SHOTS.items():
        img = Image.open(raw_dir / name).convert("RGB")
        scale = 2  # più grande: nel PDF resta nitida
        img = img.resize((img.width * scale, img.height * scale), Image.Resampling.LANCZOS)
        for box in spec["hide"]:
            box = tuple(v * scale for v in box)
            region = img.crop(box)
            small = region.resize((max(1, region.width // 14), max(1, region.height // 14)))
            region = small.resize(region.size, Image.Resampling.NEAREST).filter(ImageFilter.GaussianBlur(6))
            img.paste(region, box)
        draw = ImageDraw.Draw(img)
        font = _font(15 * scale)
        for number, box in spec["mark"]:
            x0, y0, x1, y1 = (v * scale for v in box)
            pad = 4 * scale
            draw.rounded_rectangle((x0 - pad, y0 - pad, x1 + pad, y1 + pad), radius=8 * scale,
                                   outline=GOLD, width=3 * scale)
            r = 12 * scale
            cx, cy = max(r + 2, x0 - pad), max(r + 2, y0 - pad)
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GOLD)
            draw.text((cx, cy), str(number), fill=(23, 18, 10), font=font, anchor="mm")
        out = OUT / name.replace(".jpg", ".png")
        img.save(out, optimize=True)
        made.append(out)
    return made


if __name__ == "__main__":
    for path in prepare(Path(sys.argv[1])):
        print(path.name)
