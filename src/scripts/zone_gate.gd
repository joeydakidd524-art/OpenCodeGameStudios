class_name ZoneGate
extends Node2D
## Hedge/stone barrier across the full map width with a gate gap on the road.
## Two permanent side hedge bodies (created by Main) stop walk-arounds; this
## node's middle body blocks the gap until try_open() succeeds. Sign text is
## pushed by Main via the Label2D child.

var gate_id: String = "zone2"
var required_hbp: int = 80
var required_scriptures: int = 0
var opened: bool = false
var gap_center_x: float = 1200.0
var gap_width: float = 110.0
var style: String = "hedge"  # hedge | stone | castle
var sign_label: WorldLabel
var middle_body: StaticBody2D
var middle_shape: CollisionShape2D

var _anim_t: float = 0.0


func _ready() -> void:
	sign_label = WorldLabel.new()
	sign_label.font_size = 20
	sign_label.font_color = Color("#fff6d8")
	sign_label.position = Vector2(gap_center_x, -56)
	add_child(sign_label)
	middle_body = StaticBody2D.new()
	middle_shape = CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(gap_width, 34)
	middle_shape.shape = rect
	middle_shape.position = Vector2(gap_center_x, 0)
	middle_body.add_child(middle_shape)
	add_child(middle_body)


func try_open(current_hbp: int, current_scriptures: int) -> bool:
	if opened:
		return true
	if current_hbp >= required_hbp and current_scriptures >= required_scriptures:
		opened = true
		if is_instance_valid(middle_shape):
			middle_shape.set_deferred("disabled", true)
		queue_redraw()
		return true
	return false


func set_sign(text: String) -> void:
	if is_instance_valid(sign_label):
		sign_label.text = text


func _process(delta: float) -> void:
	_anim_t += delta
	if opened:
		queue_redraw()


func _draw() -> void:
	var left_end: float = -position.x
	var right_end: float = 2400.0 - position.x
	var gl: float = gap_center_x - gap_width * 0.5
	var gr: float = gap_center_x + gap_width * 0.5
	if style == "hedge" or style == "castle":
		_draw_hedge_segment(left_end, gl)
		_draw_hedge_segment(gr, right_end)
	else:
		_draw_stone_segment(left_end, gl)
		_draw_stone_segment(gr, right_end)
	# gate pillars
	for px in [gl, gr]:
		draw_rect(Rect2(px - 9, -30, 18, 58), Color("#9aa0a8"))
		draw_rect(Rect2(px - 12, -36, 24, 8), Color("#b8bec6"))
		draw_circle(Vector2(px, -38), 7.0, Color("#d9a441"))
	# the gate itself
	if not opened:
		if style == "castle":
			draw_rect(Rect2(gl, -34, gap_width, 62), Color("#4a4f5e"))
			for i in 6:
				draw_rect(Rect2(gl + 8.0 + float(i) * (gap_width - 16.0) / 5.0, -34, 6, 62), Color("#2e323e"))
			draw_rect(Rect2(gl, -34, gap_width, 8), Color("#d9a441"))
		elif style == "stone":
			for i in 5:
				draw_rect(Rect2(gl + 6.0 + float(i) * (gap_width - 12.0) / 4.0, -30, 9, 58), Color("#6e5a44"))
			draw_rect(Rect2(gl, -34, gap_width, 9), Color("#8a6f52"))
		else:
			_draw_hedge_segment(gl, gr)
			draw_rect(Rect2(gl, -6, gap_width, 6), Color("#8a5a33"))
	else:
		# portcullis raised: short bars tucked under the lintel
		draw_rect(Rect2(gl, -40, gap_width, 10), Color("#8a5a33"))
		for i in 5:
			draw_rect(Rect2(gl + 6.0 + float(i) * (gap_width - 12.0) / 4.0, -32, 8, 10), Color("#6e5a44"))


func _draw_hedge_segment(x0: float, x1: float) -> void:
	if x1 - x0 < 8.0:
		return
	draw_rect(Rect2(x0, -14, x1 - x0, 28), Color("#3f7231"))
	var x: float = x0 + 12.0
	var i: int = 0
	while x < x1 - 6.0:
		var r: float = 13.0 + float((i * 37) % 7)
		draw_circle(Vector2(x, -6 + float((i * 13) % 9)), r, Color("#4e8a3d") if i % 2 == 0 else Color("#457c36"))
		x += 17.0
		i += 1


func _draw_stone_segment(x0: float, x1: float) -> void:
	if x1 - x0 < 8.0:
		return
	draw_rect(Rect2(x0, -20, x1 - x0, 40), Color("#8d929c"))
	draw_rect(Rect2(x0, -20, x1 - x0, 8), Color("#a8aeb8"))
	var x: float = x0 + 20.0
	while x < x1 - 10.0:
		draw_rect(Rect2(x, -8, 26, 3), Color("#767c88"))
		x += 54.0
