import argparse
from pathlib import Path

from HersheyFonts import HersheyFonts


# ==========================================
# Board dimensions and machine configuration
# ==========================================

MAX_X = 330.2       # 13 inches, in mm
MAX_Y = 228.6       # 9 inches, in mm

DEFAULT_MARGIN = 10.0
DEFAULT_HEIGHT = 10.0
DEFAULT_FEED = 800.0

PEN_UP_Z = 0.0
PEN_DOWN_Z = 5.0

EPSILON = 0.001     # Coordinate matching tolerance, in mm


# ==========================================
# Bounds checking
# ==========================================

def check_bounds(x, y, margin):
    min_x = margin
    max_x = MAX_X - margin

    min_y = margin
    max_y = MAX_Y - margin

    if not (min_x <= x <= max_x):
        raise ValueError(
            f"X coordinate {x:.3f} mm is outside "
            f"the allowed range {min_x:.3f} to {max_x:.3f} mm."
        )

    if not (min_y <= y <= max_y):
        raise ValueError(
            f"Y coordinate {y:.3f} mm is outside "
            f"the allowed range {min_y:.3f} to {max_y:.3f} mm."
        )


# ==========================================
# Text-to-G-code conversion
# ==========================================

def text_to_gcode(
    text,
    height_mm=DEFAULT_HEIGHT,
    margin=DEFAULT_MARGIN,
    feed=DEFAULT_FEED,
):
    """
    Convert text into G-code using Hershey cursive strokes.

    Text is scaled proportionally to fit both board dimensions.
    Connected consecutive segments are drawn without lifting
    the chalk between them.
    """

    # --------------------------------------
    # Validate inputs
    # --------------------------------------

    if not text.strip():
        raise ValueError("Text cannot be empty.")

    if height_mm <= 0:
        raise ValueError("Text height must be greater than zero.")

    if margin < 0:
        raise ValueError("Margin cannot be negative.")

    if 2 * margin >= MAX_X:
        raise ValueError("Margin leaves no drawable board width.")

    if 2 * margin >= MAX_Y:
        raise ValueError("Margin leaves no drawable board height.")

    if feed <= 0:
        raise ValueError("Feed rate must be greater than zero.")

    available_width = MAX_X - 2 * margin
    available_height = MAX_Y - 2 * margin

    # --------------------------------------
    # Load font and generate line segments
    # --------------------------------------

    font = HersheyFonts()
    font.load_default_font("cursive")

    lines = list(font.lines_for_text(text))

    if not lines:
        raise ValueError(
            "No drawable strokes were generated for the supplied text."
        )

    # --------------------------------------
    # Calculate original text bounds
    # --------------------------------------

    all_x = []
    all_y = []

    for (x1, y1), (x2, y2) in lines:
        all_x.extend((x1, x2))
        all_y.extend((y1, y2))

    min_x = min(all_x)
    max_x = max(all_x)
    min_y = min(all_y)
    max_y = max(all_y)

    original_width = max_x - min_x
    original_height = max_y - min_y

    if original_width <= 0 and original_height <= 0:
        raise ValueError("Text has zero width and height.")

    # --------------------------------------
    # Calculate scale to fit both dimensions
    # --------------------------------------

    height_scale = (
        height_mm / original_height
        if original_height > 0
        else float("inf")
    )

    width_scale = (
        available_width / original_width
        if original_width > 0
        else float("inf")
    )

    board_height_scale = (
        available_height / original_height
        if original_height > 0
        else float("inf")
    )

    # Scale to the requested height unless width or board
    # height requires the text to be reduced further.
    scale = min(
        height_scale,
        width_scale,
        board_height_scale,
    )

    if scale <= 0 or scale == float("inf"):
        raise ValueError("Unable to calculate a valid text scale.")

    text_width = original_width * scale
    text_height = original_height * scale

    # --------------------------------------
    # Report final text dimensions
    # --------------------------------------

    if scale < height_scale:
        print(
            "Text scaled down to fit the board.\n"
            f"Requested height: {height_mm:.2f} mm\n"
            f"Final height:     {text_height:.2f} mm\n"
            f"Final width:      {text_width:.2f} mm"
        )
    else:
        print(
            "Text fits at the requested height.\n"
            f"Final height: {text_height:.2f} mm\n"
            f"Final width:  {text_width:.2f} mm"
        )

    # --------------------------------------
    # Center text within drawable area
    # --------------------------------------

    offset_x = margin + (available_width - text_width) / 2
    offset_y = margin + (available_height - text_height) / 2

    # --------------------------------------
    # Transform font coordinates to machine coordinates
    # --------------------------------------

    def transform(x, y):
        machine_x = offset_x + (x - min_x) * scale

        # Flip the Y axis to match machine coordinates.
        machine_y = offset_y + (max_y - y) * scale

        return machine_x, machine_y

    # --------------------------------------
    # G-code helper functions
    # --------------------------------------

    gcode = []

    def raise_pen():
        gcode.append(f"G0 Z{PEN_UP_Z:.3f}")

    def lower_pen():
        gcode.append(f"G1 Z{PEN_DOWN_Z:.3f} F{feed:.1f}")

    # --------------------------------------
    # G-code setup
    # --------------------------------------

    gcode.append("; HagoRobo generated G-code")
    gcode.append(f"; Text: {text}")
    gcode.append(f"; Board size: {MAX_X:.2f} x {MAX_Y:.2f} mm")
    gcode.append(f"; Text width: {text_width:.2f} mm")
    gcode.append(f"; Text height: {text_height:.2f} mm")
    gcode.append(f"; Scale factor: {scale:.6f}")
    gcode.append(f"; Feed rate: {feed:.2f} mm/min")
    gcode.append("")
    gcode.append("G21 ; Use millimeters")
    gcode.append("G90 ; Absolute positioning")

    raise_pen()

    # --------------------------------------
    # Draw connected segments
    # --------------------------------------

    previous_end = None

    for (x1, y1), (x2, y2) in lines:
        start_x, start_y = transform(x1, y1)
        end_x, end_y = transform(x2, y2)

        check_bounds(start_x, start_y, margin)
        check_bounds(end_x, end_y, margin)

        connected = (
            previous_end is not None
            and abs(start_x - previous_end[0]) < EPSILON
            and abs(start_y - previous_end[1]) < EPSILON
        )

        if not connected:
            # A new disconnected stroke requires repositioning.
            raise_pen()

            gcode.append(
                f"G0 X{start_x:.3f} Y{start_y:.3f}"
            )

            lower_pen()

        # Draw the segment. If connected, keep the chalk down.
        gcode.append(
            f"G1 X{end_x:.3f} Y{end_y:.3f} F{feed:.1f}"
        )

        previous_end = (end_x, end_y)

    # Raise chalk after the final stroke.
    raise_pen()

    gcode.append("M5")
    gcode.append("M30")

    return "\n".join(gcode) + "\n"


# ==========================================
# Command-line interface
# ==========================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Convert text into G-code for HagoRobo. "
            "Text is proportionally scaled to fit both board "
            "dimensions, and connected consecutive segments "
            "are drawn without unnecessary pen lifts."
        )
    )

    parser.add_argument(
        "text",
        type=str,
        help="Text to write on the board.",
    )

    parser.add_argument(
        "--output",
        type=str,
        default="output.gcode",
        help="Output G-code filename (default: output.gcode).",
    )

    parser.add_argument(
        "--height",
        type=float,
        default=DEFAULT_HEIGHT,
        help="Requested maximum text height in mm (default: 10).",
    )

    parser.add_argument(
        "--margin",
        type=float,
        default=DEFAULT_MARGIN,
        help="Margin from each board edge in mm (default: 10).",
    )

    parser.add_argument(
        "--feed",
        type=float,
        default=DEFAULT_FEED,
        help="XY feed rate in mm/min (default: 800).",
    )

    args = parser.parse_args()

    try:
        gcode = text_to_gcode(
            text=args.text,
            height_mm=args.height,
            margin=args.margin,
            feed=args.feed,
        )

        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(gcode, encoding="utf-8")

        print(f"\nG-code successfully saved to: {output_path}")
        print("Review the G-code before running the robot.")

    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
