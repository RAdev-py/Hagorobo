import argparse
from pathlib import Path

from HersheyFonts import HersheyFonts


# ==========================================
# Board dimensions and machine configuration
# ==========================================

MAX_X = 330.2  # Board length: 13 inches, in mm
MAX_Y = 228.6  # Drawable height: 9 inches, in mm

DEFAULT_MARGIN = 10.0
DEFAULT_HEIGHT = 10.0
DEFAULT_FEED = 800.0

PEN_UP_Z = 0.0
PEN_DOWN_Z = 5.0


# ==========================================
# Bounds checking
# ==========================================

def check_bounds(x, y, margin):
    """
    Check whether a coordinate is inside the drawable board area.

    The margin is applied to all four edges.
    """
    min_x = margin
    max_x = MAX_X - margin

    min_y = margin
    max_y = MAX_Y - margin

    if not (min_x <= x <= max_x):
        raise ValueError(
            f"X coordinate {x:.2f} mm is outside the "
            f"allowed range {min_x:.2f} to {max_x:.2f} mm."
        )

    if not (min_y <= y <= max_y):
        raise ValueError(
            f"Y coordinate {y:.2f} mm is outside the "
            f"allowed range {min_y:.2f} to {max_y:.2f} mm."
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
    Convert text into G-code using Hershey vector-font strokes.

    The text is scaled proportionally to fit both the available
    board width and the available board height.

    Args:
        text: Text to write.
        height_mm: Maximum requested text height, in mm.
        margin: Minimum distance from the board edges, in mm.
        feed: XY movement feed rate, in mm/min.

    Returns:
        A string containing the generated G-code.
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
    # Load the Hershey font
    # --------------------------------------

    font = HersheyFonts()
    font.load_default_font("cursive")

    # Each item represents a line segment:
    # ((x1, y1), (x2, y2))
    raw_lines = list(font.lines_for_text(text))

    if not raw_lines:
        raise ValueError(
            "No drawable strokes were generated for the supplied text."
        )

    # --------------------------------------
    # Find the original text bounds
    # --------------------------------------

    all_x = []
    all_y = []

    for (x1, y1), (x2, y2) in raw_lines:
        all_x.extend([x1, x2])
        all_y.extend([y1, y2])

    min_x = min(all_x)
    max_x = max(all_x)
    min_y = min(all_y)
    max_y = max(all_y)

    original_width = max_x - min_x
    original_height = max_y - min_y

    if original_width <= 0 and original_height <= 0:
        raise ValueError("Text has zero width and height.")

    # --------------------------------------
    # Calculate the scale to fit both axes
    # --------------------------------------

    # Scale required to reach the requested height.
    if original_height > 0:
        height_scale = height_mm / original_height
        board_height_scale = available_height / original_height
    else:
        height_scale = float("inf")
        board_height_scale = float("inf")

    # Scale allowed by the available board width.
    if original_width > 0:
        width_scale = available_width / original_width
    else:
        width_scale = float("inf")

    # Use the smallest scale so the text fits in both dimensions.
    scale = min(
        height_scale,
        width_scale,
        board_height_scale,
    )

    if scale <= 0 or not scale < float("inf"):
        raise ValueError("Unable to calculate a valid text scale.")

    text_width = original_width * scale
    text_height = original_height * scale

    # --------------------------------------
    # Report the final text size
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
            "Text fits the board at the requested height.\n"
            f"Final height: {text_height:.2f} mm\n"
            f"Final width:  {text_width:.2f} mm"
        )

    # --------------------------------------
    # Center the text on the board
    # --------------------------------------

    # Available space remaining after scaling.
    remaining_width = available_width - text_width
    remaining_height = available_height - text_height

    # Center the text within the drawable area.
    offset_x = margin + remaining_width / 2
    offset_y = margin + remaining_height / 2

    # --------------------------------------
    # Transform text coordinates to machine coordinates
    # --------------------------------------

    transformed_lines = []

    for (x1, y1), (x2, y2) in raw_lines:

        # Scale and translate X coordinates.
        machine_x1 = offset_x + (x1 - min_x) * scale
        machine_x2 = offset_x + (x2 - min_x) * scale

        # Flip Y because font coordinates and machine coordinates
        # may use opposite vertical directions.
        machine_y1 = offset_y + (max_y - y1) * scale
        machine_y2 = offset_y + (max_y - y2) * scale

        # Check every endpoint against software travel limits.
        check_bounds(machine_x1, machine_y1, margin)
        check_bounds(machine_x2, machine_y2, margin)

        transformed_lines.append(
            (
                (machine_x1, machine_y1),
                (machine_x2, machine_y2),
            )
        )

    # --------------------------------------
    # Generate G-code
    # --------------------------------------

    gcode = []

    gcode.append("; HagoRobo generated G-code")
    gcode.append(f"; Text: {text}")
    gcode.append(f"; Board size: {MAX_X:.2f} x {MAX_Y:.2f} mm")
    gcode.append(f"; Text width: {text_width:.2f} mm")
    gcode.append(f"; Text height: {text_height:.2f} mm")
    gcode.append(f"; Feed rate: {feed:.2f} mm/min")
    gcode.append("")
    gcode.append("G21 ; Use millimeters")
    gcode.append("G90 ; Absolute positioning")
    gcode.append(f"G0 Z{PEN_UP_Z:.3f} ; Lift chalk")

    for (x1, y1), (x2, y2) in transformed_lines:

        # Move to the start of the stroke with chalk lifted.
        gcode.append(
            f"G0 X{x1:.3f} Y{y1:.3f}"
        )

        # Lower the chalk.
        gcode.append(
            f"G1 Z{PEN_DOWN_Z:.3f} F{feed:.1f}"
        )

        # Draw the stroke.
        gcode.append(
            f"G1 X{x2:.3f} Y{y2:.3f} F{feed:.1f}"
        )

        # Lift the chalk before moving to the next stroke.
        gcode.append(
            f"G0 Z{PEN_UP_Z:.3f}"
        )

    gcode.append("")
    gcode.append("; End of text")
    gcode.append(f"G0 Z{PEN_UP_Z:.3f}")
    gcode.append("M5")
    gcode.append("M30")

    return "\n".join(gcode) + "\n"


# ==========================================
# Command-line interface
# ==========================================

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Convert text into G-code for the HagoRobo "
            "chalkboard-writing robot. Text is automatically "
            "scaled to fit both board dimensions."
        )
    )

    parser.add_argument(
        "text",
        type=str,
        help="The text to write on the board.",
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
        help=(
            "Requested maximum text height in mm. "
            "Text may be scaled down to fit (default: 10 mm)."
        ),
    )

    parser.add_argument(
        "--margin",
        type=float,
        default=DEFAULT_MARGIN,
        help="Minimum margin from each board edge in mm (default: 10 mm).",
    )

    parser.add_argument(
        "--feed",
        type=float,
        default=DEFAULT_FEED,
        help="XY movement feed rate in mm/min (default: 800).",
    )

    args = parser.parse_args()

    # --------------------------------------
    # Convert the input text
    # --------------------------------------

    try:
        gcode = text_to_gcode(
            text=args.text,
            height_mm=args.height,
            margin=args.margin,
            feed=args.feed,
        )

        # ----------------------------------
        # Save the G-code file
        # ----------------------------------

        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(gcode, encoding="utf-8")

        print(f"\nG-code successfully saved to: {output_path}")
        print("Review the generated file before running the robot.")

    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()