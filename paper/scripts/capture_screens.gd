extends SceneTree
## Captures game screenshots for the paper. Needs a rendering window (not --headless)
## and the simulator bridge running so the haptics widget shows a layout.
## Run: godot --path game --resolution 1280x720 --script ../paper/scripts/capture_screens.gd

var game: Node
var out_dir := ""


func _initialize() -> void:
	out_dir = ProjectSettings.globalize_path("res://").path_join("../paper/figures").simplify_path()
	_run.call_deferred()


func _shot(name: String) -> void:
	await process_frame
	await process_frame
	var img := root.get_viewport().get_texture().get_image()
	img.save_png(out_dir.path_join(name))
	print("saved ", name)


func _wait(s: float) -> void:
	await create_timer(s).timeout


func _run() -> void:
	game = load("res://scenes/main.tscn").instantiate()
	# Alternate ports so a running game instance is not disturbed.
	var client: Node = game.get_node("haptics_client")
	client.bridge_port = 9100
	client.telemetry_port = 9101
	root.add_child(game)
	await _wait(1.0)
	await _shot("screen_title.png")

	# Orbiting target, visible, full debug widget, haptics enabled.
	game.hidden_mode = false
	game._start_scenario(game.Scenario.ORBIT)
	game.haptics_latch = true
	game.hud.set_widget_mode(game.hud.Widget.FULL)
	await _wait(1.5)
	var d: Node3D = game.drones.values()[0]
	var p: Vector3 = d.global_position
	game.player.look_at(Vector3(p.x, game.player.global_position.y, p.z))
	game.player.rotate_y(deg_to_rad(12.0))
	await _wait(0.3)
	await _shot("screen_orbit_debug.png")

	# Survival round with several drones, motors-only widget.
	game._start_scenario(game.Scenario.SURVIVAL)
	game.haptics_latch = true
	game.hud.set_widget_mode(game.hud.Widget.MOTORS)
	game.hidden_mode = false
	await _wait(9.0)
	if not game.drones.is_empty():
		var q: Vector3 = game.drones.values()[0].global_position
		game.player.look_at(Vector3(q.x, game.player.global_position.y, q.z))
	await _wait(0.3)
	await _shot("screen_survival.png")
	quit()
