// ZERO Sievert 1.5.0 Legacy VM | GMLoader ImportPostCSX
// Run after scripts rebuilding scr_player_state_move.
var ltRoot = Data.Code.ByName("gml_GlobalScript_scr_player_state_move");
if (ltRoot == null || Data.Code.ByName("gml_GlobalScript_lt15") != null)
    throw new InvalidOperationException("[HoldToToggleFlashlight] Unexpected movement script or duplicate patch.");

var ltSource = @"
global.lt15_pending = undefined;

// Vanilla already checked input locks and action priority at this call site.
function lt15_press() {
    var _key = global.kb_now[9];
    if (!(keyboard_check_pressed(_key) || mouse_check_button_pressed(_key)))
        return player_action_toggle_laser();
    global.lt15_pending = { owner: id, where: room, slot: weapon_slot_now,
        item: arma_now, started: current_time, seen: current_time };
    return true;
}

function lt15_step() {
    var _s = global.lt15_pending;
    if (!is_undefined(_s)) {
        var _key = global.kb_now[9];
        var _held = keyboard_check(_key) || mouse_check_button(_key);
        if (_s.owner != id || _s.where != room || _s.slot != weapon_slot_now ||
            _s.item != arma_now || switching_weapon || !window_has_focus() ||
            mods_api5_ui_input_locked() || instance_exists(obj_radial_menu) ||
            global.kb_pressed[8] || current_time - _s.seen > 500) {
            global.lt15_pending = undefined;
        } else if (current_time - _s.started >= 200) {
            global.lt15_pending = undefined;
            player_action_toggle_torch();
        } else if (!_held) {
            global.lt15_pending = undefined;
            player_action_toggle_laser();
        } else {
            _s.seen = current_time;
        }
    }
    player_update_weapon_torch();
}
";

var ltImports = new CodeImportGroup(Data, null, defaultDecompSettings);
ltImports.QueueReplace("gml_GlobalScript_lt15", ltSource);
ltImports.Import(true);

// Replace only zero-argument direct calls in the movement root. In particular
// the helpers' calls to the original functions must never be redirected.
void LtRedirect(string from, string to)
{
    var calls = ltRoot.Instructions.Where(i =>
        i.Kind == UndertaleInstruction.Opcode.Call && i.ValueFunction != null &&
        i.ValueFunction.Name.Content == from).ToList();
    var target = Data.Functions.ByName("gml_Script_" + to);
    if (target == null || calls.Count != 1 ||
        calls.Any(i => i.ArgumentsCount != 0 || i.Type1 != UndertaleInstruction.DataType.Int32))
        throw new InvalidOperationException("[HoldToToggleFlashlight] Unexpected VM call layout for " + from);
    foreach (var ins in calls) ins.ValueFunction = target;
}
LtRedirect("gml_Script_player_action_toggle_laser", "lt15_press");
LtRedirect("gml_Script_player_update_weapon_torch", "lt15_step");
Log.Information("[HoldToToggleFlashlight] Installed hold to toggle flashlight.");
