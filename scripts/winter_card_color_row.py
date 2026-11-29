"""Print the same three pencil-test columns on every One Wish at a Time card."""

LEFT_EDGE_PT = 54
COLUMN_PITCH_PT = 126
CIRCLE_RADIUS_PT = 15
CENTER_Y_PT = 70.5
LABEL_BASELINE_PT = 40.5


def color_centers():
    return tuple(LEFT_EDGE_PT + (column + 0.5) * COLUMN_PITCH_PT for column in (1, 2, 3))


def draw_color_row(canvas, color_names):
    if len(color_names) != 3:
        raise ValueError("Every card needs three pencil-test colors")
    canvas.saveState()
    canvas.setFillGray(0)
    canvas.setStrokeGray(0)
    canvas.setFont("Wish", 16)
    canvas.drawCentredString(LEFT_EDGE_PT + COLUMN_PITCH_PT / 2, 57, "Try your colors")
    canvas.setLineWidth(1.3)
    canvas.setFont("Page", 14)
    for center, name in zip(color_centers(), color_names):
        if canvas.stringWidth(name, "Page", 14) > COLUMN_PITCH_PT - 12:
            raise ValueError(f"Color name exceeds its column: {name}")
        canvas.circle(center, CENTER_Y_PT, CIRCLE_RADIUS_PT)
        canvas.drawCentredString(center, LABEL_BASELINE_PT, name)
    canvas.restoreState()
