class_name PrincessNPC
extends Node2D
## The chosen princess at the castle. Respectful, age-appropriate portrayal:
## she represents a virtue (Wisdom/Courage/Kindness) the boy earns an audience
## with. Colors/icon update when the player switches princess at a shrine.

var princess_id: String = "aurelia"
var display_name: String = "Princess Aurelia"
var dress_color: Color = Color("#d9a441")
var hair_color: Color = Color("#e8c05a")

var _t: float = 0.0


func apply_princess(pid: String, pname: String, color_hex: String) -> void:
	princess_id = pid
	display_name = pname
	dress_color = Color(color_hex)
	hair_color = Color("#e8c05a") if pid == "aurelia" else (Color("#7a4a2c") if pid == "brianna" else Color("#4a3220"))
	queue_redraw()


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _draw() -> void:
	var bob: float = sin(_t * 1.8) * 1.5
	draw_circle(Vector2(0, 24), 16.0, Color(0, 0, 0, 0.22))
	# gown
	draw_colored_polygon(PackedVector2Array([Vector2(-16, -2 + bob), Vector2(16, -2 + bob), Vector2(22, 24), Vector2(-22, 24)]), dress_color)
	draw_colored_polygon(PackedVector2Array([Vector2(-16, -2 + bob), Vector2(16, -2 + bob), Vector2(10, 24), Vector2(-10, 24)]), dress_color.lightened(0.12))
	draw_rect(Rect2(-7, -14 + bob, 14, 13), dress_color.darkened(0.12))
	# head + hair
	draw_circle(Vector2(0, -20 + bob), 10.0, Color("#f0c297"))
	draw_circle(Vector2(-7, -22 + bob), 7.0, hair_color)
	draw_circle(Vector2(7, -22 + bob), 7.0, hair_color)
	draw_rect(Rect2(-10, -30 + bob, 20, 9), hair_color)
	draw_circle(Vector2(-3, -19 + bob), 1.4, Color("#241a12"))
	draw_circle(Vector2(3, -19 + bob), 1.4, Color("#241a12"))
	draw_arc(Vector2(0, -16 + bob), 4.0, 0.4, PI - 0.4, 10, Color("#8a5a40"), 1.6)
	# crown
	var cy: float = -34 + bob
	draw_colored_polygon(PackedVector2Array([Vector2(-9, cy + 6), Vector2(-9, cy - 3), Vector2(-3, cy + 2), Vector2(0, cy - 5), Vector2(3, cy + 2), Vector2(9, cy - 3), Vector2(9, cy + 6)]), Color("#e8bc55"))
	draw_circle(Vector2(0, cy + 2), 2.2, Color("#b33a3a"))
	# virtue icon held before her
	match princess_id:
		"aurelia":
			draw_rect(Rect2(-8, -2 + bob, 16, 12), Color("#f5eedd"))
			draw_line(Vector2(0, -2 + bob), Vector2(0, 10 + bob), Color("#9a8f74"), 2.0)
		"brianna":
			draw_line(Vector2(-6, 8 + bob), Vector2(8, -8 + bob), Color("#dfe6ee"), 4.0)
			draw_line(Vector2(-8, -2 + bob), Vector2(-2, 4 + bob), Color("#d9a441"), 3.0)
		_:
			draw_circle(Vector2(-5, -2 + bob), 5.0, Color("#d95763"))
			draw_circle(Vector2(5, -2 + bob), 5.0, Color("#d95763"))
			draw_colored_polygon(PackedVector2Array([Vector2(-9, 0 + bob), Vector2(9, 0 + bob), Vector2(0, 11 + bob)]), Color("#d95763"))
