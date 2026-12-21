// ZERO Sievert 1.5.0 Legacy VM | GMLoader ImportPostCSX
// Run after any script that rebuilds scr_player_state_move.
// Keyboard or mouse reload binding (action 7), vanilla ammo list (action 23).
// Adjust the hold thresholds in hr15_step. No other files required.
var hrRoot = Data.Code.ByName("gml_GlobalScript_scr_player_state_move");
if (hrRoot == null || Data.Code.ByName("gml_GlobalScript_hr15") != null)
    throw new InvalidOperationException("[HoldToSwitchAmmo] Expected an unpatched 1.5 VM movement script.");

var hrSource = @"
global.hr15_state = undefined;
global.hr15_block = false;

function hr15_cancel() {
    var _s = global.hr15_state;
    if (!is_undefined(_s) && _s.opened) global.change_ammo_now = false;
    global.hr15_state = undefined;
}

// Match update_keyboard_input for keyboard and mouse. The action arrays
// also include gamepad input, which must stay on its native path.
function hr15_held() {
    return keyboard_check(global.kb_now[7]) || mouse_check_button(global.kb_now[7]);
}

// First call in the movement step. Keep the game's input lock authoritative.
function hr15_lock() {
    var _locked = mods_api5_ui_input_locked();
    var _s = global.hr15_state;
    // After cancellation, keep the wheel reserved until the key is up.
    global.hr15_block = global.hr15_block && hr15_held();
    if (!is_undefined(_s)) {
        global.hr15_block = true;
        if (_locked || _s.owner != id || _s.where != room ||
            _s.slot != weapon_slot_now || _s.item != arma_now ||
            switching_weapon || reloading || !item_exists(arma_now) ||
            !window_has_focus() || overlay_active_checked() || coop_chat_typing() ||
            instance_exists(obj_radial_menu) || keyboard_check_pressed(vk_escape) ||
            global.kb_pressed[23] || global.kb_pressed[7] ||
            current_time - _s.seen > 500) {
            hr15_cancel();
        }
    }
    return _locked;
}

// Only the normal reload call is redirected. Jam clearing, special reload
// timing, controllers and scripted reloads keep their existing paths.
function hr15_press() {
    var _key = global.kb_now[7];
    if (global.kb_pressed[23]) return false;
    if (!(keyboard_check_pressed(_key) || mouse_check_button_pressed(_key)) ||
        reloading || switching_weapon ||
        global.change_ammo_now || !item_exists(arma_now) ||
        !player_loadout_exists(self, weapon_slot_now)) {
        return player_action_reload();
    }
    global.hr15_state = { owner: id, where: room, slot: weapon_slot_now,
        item: arma_now, started: current_time, seen: current_time,
        opened: false, moved: false, initial: -1 };
    global.hr15_block = true;
    return true;
}

function hr15_release_unchanged(_elapsed) {
    hr15_cancel();
    if (_elapsed > 250) return false;
    return player_action_reload();
}

function hr15_step() {
    var _s = global.hr15_state;
    if (is_undefined(_s)) return player_action_change_ammo();
    _s.seen = current_time;
    var _held = global.kb_hold[7] && hr15_held();
    var _dir = mouse_wheel_up() - mouse_wheel_down();
    var _elapsed = current_time - _s.started;
    var _open = _dir != 0 || _elapsed >= 150;
    if (switching_weapon || reloading || _s.item != arma_now ||
        _s.slot != weapon_slot_now || shoot_input || !window_has_focus() ||
        state != scr_player_state_move || instance_exists(obj_radial_menu)) {
        hr15_cancel();
        return false;
    }
    if (!_s.opened) {
        if (global.change_ammo_now) {
            hr15_cancel();
            return false;
        }
        // Release can land on the first frame past the opening threshold.
        if (!_held && _dir == 0) return hr15_release_unchanged(_elapsed);
        if (!_open) return true;
        // Ask vanilla to build its inventory lists and current-type notice.
        // Vanilla closes the list after building it while moving. Clear stale
        // entries first so a rejected open cannot revive an earlier list.
        ds_list_clear(global.list_ammo_id);
        var _old = global.kb_pressed[23];
        global.kb_pressed[23] = true;
        player_action_change_ammo();
        global.kb_pressed[23] = _old;
        if (ds_list_size(global.list_ammo_id) == 0 || reloading || switching_weapon ||
            (!global.change_ammo_now && hspd == 0 && vspd == 0)) {
            hr15_cancel();
            return false;
        }
        global.change_ammo_now = true;
        _s.opened = true;
        _s.initial = ds_list_find_index(global.list_ammo_id,
            player_loadout_get_ammo_item(self, weapon_slot_now));
        global.change_ammo_scelta = _s.initial;
    }
    var _n = ds_list_size(global.list_ammo_id);
    if (!global.change_ammo_now || _n <= 0) {
        hr15_cancel();
        return false;
    }
    // A loaded type with no spare stock is absent from the list. Start
    // outside it so the first tick reaches the nearest end in either direction.
    var _before = global.change_ammo_scelta;
    if (_before < 0 && _dir < 0) _before = _n;
    var _next = clamp(_before + _dir, 0, _n - 1);
    if (_dir != 0 && _next != _before) _s.moved = true;
    if (_held) {
        if (_dir != 0) global.change_ammo_scelta = _next;
        return true;
    }
    if (!_s.moved || _next == _s.initial) return hr15_release_unchanged(_elapsed);
    // Vanilla reads this frame's wheel BEFORE forced confirmation. Pass
    // the pre-tick index so a release-frame tick is counted exactly once.
    global.change_ammo_scelta = _before;
    global.hr15_state = undefined;
    return player_action_change_ammo(true);
}

function hr15_interact() {
    if (global.hr15_block) return false;
    return player_action_interactable_scroll();
}

function hr15_wheel_up() {
    if (global.hr15_block) return false;
    return mouse_wheel_up();
}
function hr15_wheel_down() {
    if (global.hr15_block) return false;
    return mouse_wheel_down();
}
";

var hrImports = new CodeImportGroup(Data, null, defaultDecompSettings);
hrImports.QueueReplace("gml_GlobalScript_hr15", hrSource);
hrImports.Import(true);

// Replace only zero-argument direct calls in the movement root. In particular
// the helpers' calls to the original functions must never be redirected.
void HrRedirect(string from, string to, bool required)
{
    var calls = hrRoot.Instructions.Where(i =>
        i.Kind == UndertaleInstruction.Opcode.Call && i.ValueFunction != null &&
        i.ValueFunction.Name.Content == from).ToList();
    var target = Data.Functions.ByName("gml_Script_" + to);
    if (target == null || (required && calls.Count != 1) ||
        calls.Any(i => i.ArgumentsCount != 0 || i.Type1 != UndertaleInstruction.DataType.Int32))
        throw new InvalidOperationException("[HoldToSwitchAmmo] Unexpected VM call layout for " + from);
    foreach (var ins in calls) ins.ValueFunction = target;
}
HrRedirect("gml_Script_mods_api5_ui_input_locked", "hr15_lock", true);
HrRedirect("gml_Script_player_action_reload", "hr15_press", true);
HrRedirect("gml_Script_player_action_change_ammo", "hr15_step", true);
HrRedirect("gml_Script_player_action_interactable_scroll", "hr15_interact", true);
HrRedirect("mouse_wheel_up", "hr15_wheel_up", false);
HrRedirect("mouse_wheel_down", "hr15_wheel_down", false);
Log.Information("[HoldToSwitchAmmo] Installed tap reload / hold to open, scroll to select.");
