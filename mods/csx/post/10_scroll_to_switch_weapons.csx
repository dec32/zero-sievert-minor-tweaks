// ZERO Sievert / GMLoader (Senjay-id), post phase.
// All runtime GML is embedded here; no other mod files are needed.
var bmwRoots = Data.Code.Where(c => c.ParentEntry == null && c.Name != null
    && c.Name.Content == "gml_GlobalScript_scr_player_state_move").ToArray();
if (bmwRoots.Length != 1)
    throw new InvalidOperationException("[ScrollToSwitchWeapons] Expected one movement-state root.");

var bmwContext = new GlobalDecompileContext(Data);
string bmwSource = new Underanalyzer.Decompiler.DecompileContext(
    bmwContext, bmwRoots[0], defaultDecompSettings ?? Data.ToolInfo.DecompilerSettings)
    .DecompileToString();
if (bmwSource.Contains("bmw_ammo_was_open"))
    throw new InvalidOperationException("[ScrollToSwitchWeapons] Already patched; rebuild from the original backup.");

var bmwEntry = new Regex(@"\bfunction\s+scr_player_state_move\s*\(\s*\)\s*\{");
// Newer VM builds order the list before scrolling; preserve that native step.
var bmwSite = new Regex(@"(?<collect>\bplayer_collect_interactables\s*\(\s*\)\s*;\s*(?:ux_interact_list_order\s*\(\s*\)\s*;\s*)?)player_action_interactable_scroll\s*\(\s*\)\s*;");
if (bmwEntry.Matches(bmwSource).Count != 1 || bmwSite.Matches(bmwSource).Count != 1)
    throw new InvalidOperationException("[ScrollToSwitchWeapons] Movement-state layout is unsupported or modified by another mod.");

// Validate the collection order before inserting anything. A stale or partly
// collected interaction list could allow wheel switching with multiple options.
var bmwSiteMatch = bmwSite.Match(bmwSource);
int bmwReset = bmwSource.IndexOf("player_reset_interactable(", StringComparison.Ordinal);
int bmwNearby = bmwSource.IndexOf("player_collect_nearby_interactables(", StringComparison.Ordinal);
int bmwAmmo = bmwSource.IndexOf("player_action_change_ammo(", StringComparison.Ordinal);
if (bmwReset < 0 || bmwNearby <= bmwReset || bmwAmmo <= bmwNearby
    || bmwSiteMatch.Index <= bmwAmmo
    || !bmwSource.Contains("player_action_change_weapon("))
    throw new InvalidOperationException("[ScrollToSwitchWeapons] Expected native input/interaction order was not found.");

// Follow the same UI input lock as native weapon switching when available.
string bmwInputAllowed = Regex.IsMatch(bmwSource, @"\bvar\s+_mods_locked\s*=")
    ? "!_mods_locked" : "true";
string bmwGml = @"
    // Only multiple interaction options need exclusive use of the wheel.
    if (ds_list_size(global.list_interact) <= 1
        && " + bmwInputAllowed + @"
        && !bmw_ammo_was_open && !global.change_ammo_now
        && state == scr_player_state_move
        && !switching_weapon && !platform_overlay_active()
        && !global.kb_pressed[15] && !global.kb_pressed[16]
        && (weapon_slot_now == 1 || weapon_slot_now == 2)
        && (mouse_wheel_up() || mouse_wheel_down()))
    {
        var bmw_target_slot = (weapon_slot_now == 1) ? 2 : 1;
        if (player_loadout_exists(id, bmw_target_slot))
        {
            var bmw_target_item = player_loadout_get_item(id, bmw_target_slot);
            if (item_get_category(bmw_target_item) == ""weapon"")
                player_action_change_weapon(bmw_target_slot);
        }
    }
";
// Snapshot before native ammo handling: closing its selector must not reuse
// the same wheel event to change weapons. Keep both native interaction calls.
string bmwPatched = bmwSite.Replace(bmwSource, match =>
    match.Groups["collect"].Value + bmwGml
    + "\n    player_action_interactable_scroll();", 1);
bmwPatched = bmwEntry.Replace(bmwPatched, match => match.Value
    + "\n    var bmw_ammo_was_open = global.change_ammo_now;\n", 1);

var bmwImports = new CodeImportGroup(Data, null, defaultDecompSettings)
{
    ThrowOnNoOpFindReplace = true
};
bmwImports.QueueReplace(bmwRoots[0], bmwPatched);
bmwImports.Import(true);
Log.Information("[ScrollToSwitchWeapons] Patched movement state; native interaction scrolling preserved.");
