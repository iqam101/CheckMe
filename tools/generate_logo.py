"""Generate the CheckMe logo, app icon and UI marks.

The mark is a chip: a rounded square with pin notches down each side, finished in
the same dark embossed glass as the interface, carrying an orange check. The chip
says "hardware", the check says "verified" - which is the whole product in one
glyph. It is drawn from primitives rather than traced from an image so it stays
sharp at 16 px and can be regenerated at any size:

    .venv\\Scripts\\python.exe tools\\generate_logo.py

Everything is drawn at 8x and downsampled with LANCZOS, which is what keeps the
diagonal of the check clean at icon sizes.
"""

import os

from PIL import Image, ImageDraw, ImageFilter

ORANGE, ORANGE_BRIGHT = "#ff6a00", "#ff8c3a"
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "src", "brand", "assets")

SS = 8  # supersampling factor


def _rgba(hex_color: str, alpha: int = 255):
    hex_color = hex_color.lstrip("#")
    return (int(hex_color[0:2], 16), int(hex_color[2:4], 16),
            int(hex_color[4:6], 16), alpha)


def _vertical_gradient(size, top, bottom):
    """A vertical linear gradient, built one row at a time."""
    width, height = size
    gradient = Image.new("RGBA", (1, height))
    pixels = gradient.load()
    for y in range(height):
        t = y / max(1, height - 1)
        pixels[0, y] = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(4))
    return gradient.resize((width, height), Image.BILINEAR)


def _radial_glow(size, center, radius, color):
    """A soft radial falloff, drawn small and blurred up so it stays cheap."""
    width, height = size
    glow = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(glow)
    draw.ellipse(
        [center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius],
        fill=255,
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius * 0.55))
    tinted = Image.new("RGBA", (width, height), color)
    tinted.putalpha(glow)
    return tinted


def _chip_mask(size, radius, pin_count=3):
    """Mask for the chip body: a rounded square with pin notches on all four sides."""
    width, height = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=radius, fill=255)

    # Notches are cut out of the body so the pins read as gaps in the silhouette,
    # which survives downsampling better than pins added outside it.
    notch_w = width * 0.085
    notch_d = width * 0.055
    span = height * 0.56
    start = (height - span) / 2
    step = span / (pin_count - 1) if pin_count > 1 else 0

    for i in range(pin_count):
        offset = start + step * i
        # left and right
        draw.rounded_rectangle(
            [-notch_d, offset - notch_w / 2, notch_d, offset + notch_w / 2],
            radius=notch_d * 0.5, fill=0)
        draw.rounded_rectangle(
            [width - notch_d, offset - notch_w / 2, width + notch_d, offset + notch_w / 2],
            radius=notch_d * 0.5, fill=0)
        # top and bottom
        draw.rounded_rectangle(
            [offset - notch_w / 2, -notch_d, offset + notch_w / 2, notch_d],
            radius=notch_d * 0.5, fill=0)
        draw.rounded_rectangle(
            [offset - notch_w / 2, height - notch_d, offset + notch_w / 2, height + notch_d],
            radius=notch_d * 0.5, fill=0)
    return mask


def _check_path(size):
    """The three points of the check, as a fraction of the canvas."""
    w, h = size
    return [(w * 0.295, h * 0.520), (w * 0.442, h * 0.665), (w * 0.730, h * 0.355)]


def _draw_check(canvas, size, color, width_factor=0.115, blur=0):
    """Draw the check as a round-capped, round-jointed stroke."""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    points = _check_path(size)
    stroke = size[0] * width_factor

    draw.line(points, fill=color, width=round(stroke), joint="curve")
    # PIL has no round caps, so cap the ends with circles.
    for x, y in (points[0], points[2]):
        draw.ellipse([x - stroke / 2, y - stroke / 2, x + stroke / 2, y + stroke / 2],
                     fill=color)

    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(layer)
    return canvas


def build_mark(px: int, padded: bool = True) -> Image.Image:
    """Render the chip mark at `px` pixels square."""
    size = (px * SS, px * SS)
    w, h = size

    # Inset the body slightly so the glow and pins have room inside the canvas.
    inset = w * 0.055 if padded else 0.0
    body_box = (round(w - inset * 2), round(h - inset * 2))
    radius = body_box[0] * 0.265

    canvas = Image.new("RGBA", size, (0, 0, 0, 0))

    # --- chip body: dark glass with a vertical gradient --------------------
    # Deliberately no orange bloom in or behind the body. Earlier passes lit it
    # from below and the result read as a flare rather than a chip - orange is
    # reserved for the check, which is what should carry the eye.
    body = _vertical_gradient(body_box, _rgba("#2b2b35"), _rgba("#0a0a0e"))
    mask = _chip_mask(body_box, radius)

    # Specular sheen across the upper-left shoulder: the cue that sells glass.
    # _radial_glow blurs by 55% of its radius, so it reaches well past it: keep
    # the radius small or the sheen washes out the entire face.
    sheen = _radial_glow(
        body_box, (body_box[0] * 0.20, body_box[1] * 0.06),
        body_box[0] * 0.24, _rgba("#ffffff", 34))
    body.alpha_composite(sheen)
    body.putalpha(mask)

    # --- embossed edges ----------------------------------------------------
    # Highlight and shadow are drawn as separate full outlines, then faded with a
    # vertical ramp so each only shows on its own side of the bevel. Drawing an
    # arc instead leaves a visible stray stroke across the face.
    line_w = max(1, round(body_box[0] * 0.018))
    outline_box = [line_w * 0.5, line_w * 0.5,
                   body_box[0] - line_w * 0.5, body_box[1] - line_w * 0.5]

    def _edge(color, fade_top_to_bottom: bool):
        layer = Image.new("RGBA", body_box, (0, 0, 0, 0))
        ImageDraw.Draw(layer).rounded_rectangle(
            outline_box, radius=radius, outline=color, width=line_w)
        ramp = _vertical_gradient(
            body_box,
            (255, 255, 255, 255 if fade_top_to_bottom else 0),
            (255, 255, 255, 0 if fade_top_to_bottom else 255))
        combined = Image.new("L", body_box, 0)
        combined.paste(
            Image.eval(layer.getchannel("A"), lambda a: a),
            (0, 0),
            ramp.getchannel("A"))
        layer.putalpha(Image.composite(combined, Image.new("L", body_box, 0), mask))
        return layer

    body.alpha_composite(_edge(_rgba("#ffffff", 120), fade_top_to_bottom=True))
    body.alpha_composite(_edge(_rgba("#000000", 150), fade_top_to_bottom=False))

    canvas.alpha_composite(body, (round(inset), round(inset)))

    # --- the check ---------------------------------------------------------
    # A soft orange bloom under the stroke, then the stroke itself, then a thin
    # bright core so it looks lit rather than painted on.
    _draw_check(canvas, size, _rgba(ORANGE, 70),
                width_factor=0.145, blur=w * 0.016)
    _draw_check(canvas, size, _rgba(ORANGE), width_factor=0.108)
    _draw_check(canvas, size, _rgba(ORANGE_BRIGHT, 170), width_factor=0.048)

    return canvas.resize((px, px), Image.LANCZOS)


def build_wordmark(height: int = 128) -> Image.Image:
    """The mark beside the product name, for the sidebar and the installer."""
    mark_px = height
    gap = round(height * 0.26)
    # Text is drawn by the UI itself; this image is the mark plus breathing room.
    canvas = Image.new("RGBA", (mark_px + gap, height), (0, 0, 0, 0))
    canvas.alpha_composite(build_mark(mark_px), (0, 0))
    return canvas


def main():
    os.makedirs(ASSETS, exist_ok=True)

    # PNGs the UI loads. 2x variants keep the mark crisp on scaled displays.
    for name, px in (("logo_32", 32), ("logo_48", 48), ("logo_64", 64),
                     ("logo_96", 96), ("logo_256", 256), ("logo_512", 512)):
        path = os.path.join(ASSETS, f"{name}.png")
        build_mark(px).save(path)
        print("wrote", path)

    # Windows icon for the executable, the title bar and the installer.
    ico_sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [build_mark(px) for px in ico_sizes]
    ico_path = os.path.join(ASSETS, "checkme.ico")
    frames[-1].save(ico_path, format="ICO",
                    sizes=[(px, px) for px in ico_sizes],
                    append_images=frames[:-1])
    print("wrote", ico_path)


if __name__ == "__main__":
    main()
