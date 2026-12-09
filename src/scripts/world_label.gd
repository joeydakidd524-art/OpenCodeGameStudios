class_name WorldLabel
extends Node2D
## Centred world-space text drawn with the fallback font.
## (Label2D is unavailable in some builds/environments, so the game must not
## depend on it; this node works everywhere and supports multi-line text.)

var text: String = "":
	set(value):
		text = value
		queue_redraw()
var font_size: int = 16:
	set(value):
		font_size = value
		queue_redraw()
var font_color: Color = Color.WHITE
var outline_color: Color = Color(0, 0, 0, 0.85)
var outline_size: int = 6


func _draw() -> void:
	if text == "":
		return
	var font: Font = ThemeDB.fallback_font
	if font == null:
		return
	var lines: PackedStringArray = text.split("\n")
	var total_h: float = float(lines.size()) * float(font_size) * 1.25
	var y: float = -total_h * 0.5 + float(font_size)
	for line in lines:
		var w: float = font.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size).x
		var pos := Vector2(-w * 0.5, y)
		if outline_size > 0:
			draw_string_outline(font, pos, line, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, outline_size, outline_color)
		draw_string(font, pos, line, HORIZONTAL_ALIGNMENT_LEFT, -1, font_size, font_color)
		y += float(font_size) * 1.25
