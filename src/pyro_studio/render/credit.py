"""FFmpeg drawtext filter that shows an asset's creator credit in a corner while it is on screen."""

from pathlib import Path

FONT = Path("C:/Windows/Fonts/arialbd.ttf")


def _escape(text: str) -> str:
    for char in ("\\", ":", "'", "%"):
        text = text.replace(char, "\\" + char)
    return text


def credit_filter(
    text: str, start_s: float, end_s: float, *, font: Path = FONT, corner: str = "bottom_left"
) -> str:
    """drawtext with a soft shadow, inside the 9:16 safe area (clear of platform buttons)."""
    x = "w*0.05" if "left" in corner else "w*0.95-text_w"
    y = "h*0.86" if "bottom" in corner else "h*0.12"
    font_arg = str(font).replace("\\", "/").replace(":", "\\:")
    return (
        f"drawtext=fontfile='{font_arg}':text='{_escape(text)}':fontsize=h*0.022:fontcolor=white@0.92:"
        f"shadowcolor=black@0.7:shadowx=2:shadowy=2:x={x}:y={y}:enable='between(t,{start_s:.3f},{end_s:.3f})'"
    )
