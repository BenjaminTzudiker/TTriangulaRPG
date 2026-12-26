"""Tests for Character Creator & Scenario Creator backend: persistence, validation,
JSON/TOML/ZIP import & export, live previews, cover overlay, frozen room snapshots, and HTTP API."""

from __future__ import annotations

import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest
from stamina_engine.abilities.tree import TREE_ABILITIES, is_ability_in_version
from stamina_engine.core.errors import ConfigError
from stamina_engine.experiments.scenario import load_scenario
from stamina_engine.model.build import Build

from web.server.builder import (
    builder_schema,
    preview_character,
    preview_cover,
    preview_scenario,
)
from web.server.catalog import (
    catalog,
    get_builtin_build,
    get_builtin_scenario_spec,
    scenario_from_match_spec,
)
from web.server.http_app import ArenaHTTPServer
from web.server.library import (
    CustomLibrary,
    export_character_json,
    export_character_toml,
    export_scenario_json,
    export_scenario_zip,
    parse_imported_character,
    parse_imported_scenario,
    validate_slug,
)
from web.server.match import Room, RoomManager


def _sample_fighter_build(
    *, budget: str = "check", abilities: list[str] | None = None
) -> dict[str, Any]:
    return {
        "level": 6,
        "attributes": {"STR": 2, "AGI": 2, "FIN": 1, "INT": 0, "WIL": 0, "CUN": 0},
        "cores": ["fighter"],
        "abilities": abilities if abilities is not None else ["great_weapon_training"],
        "budget": budget,
        "loadouts": {
            "main": {"weapon": "greatsword", "grip": "two", "armor": "medium"},
            "backup": {"weapon": "dagger", "grip": "one", "armor": "medium"},
        },
    }


def _sample_map_text() -> str:
    return "\n".join(
        [
            "########",
            "#......#",
            "#..==..#",
            "#......#",
            "########",
        ]
    )


def test_builder_schema_and_builtin_cloning() -> None:
    schema = builder_schema("v0.13.3")
    assert schema["ruleset"] == "v0.13.3"
    assert schema["equipment_table"] == "v0_13_3"
    assert len(schema["cores"]) == 4
    fighter_core = next(c for c in schema["cores"] if c["id"] == "fighter")
    assert "+1 escalation" in fighter_core["summary"]
    assert any("+1 escalation" in line for line in fighter_core["details"])
    assert any("start of your turn" in line for line in fighter_core["details"])
    barb_core = next(c for c in schema["cores"] if c["id"] == "barbarian")
    assert "base cost" in barb_core["summary"]
    assert any("at least 1 HP" in line for line in barb_core["details"])
    monk_core = next(c for c in schema["cores"] if c["id"] == "monk")
    assert "up to 2" in monk_core["summary"]
    assert any("+2 if using a shield" in line for line in monk_core["details"])
    rogue_core = next(c for c in schema["cores"] if c["id"] == "rogue")
    assert "1 + CUN" in rogue_core["summary"]
    assert any("next turn ends" in line for line in rogue_core["details"])
    tree_ids = {ab["id"] for ab in schema["class_trees"]["abilities"]}
    assert len(tree_ids) == 28
    assert "quick_throw" in tree_ids
    assert "patient_opportunist" in tree_ids
    assert "duelist" not in tree_ids
    assert set(schema["class_trees"]["by_tree"].keys()) == {"fighter", "rogue", "barbarian", "monk"}

    # v0.13.4 schema: 32 abilities (5 added, Patient Opportunist shelved), 2+CUN core
    schema_134 = builder_schema("v0.13.4")
    assert schema_134["ruleset"] == "v0.13.4"
    assert schema_134["equipment_table"] == "v0_13_3"
    rogue_134 = next(c for c in schema_134["cores"] if c["id"] == "rogue")
    assert "2 + CUN" in rogue_134["summary"]
    assert any("slip" in line.lower() for line in rogue_134["details"])
    ids_134 = {ab["id"] for ab in schema_134["class_trees"]["abilities"]}
    assert len(ids_134) == 32
    assert {"duelist", "off_balance", "slip_away", "clean_escape", "trained_guard"} <= ids_134
    assert "patient_opportunist" not in ids_134
    tg = next(ab for ab in schema_134["class_trees"]["abilities"] if ab["id"] == "trained_guard")
    assert tg["attr_prereqs"] == [{"attr": "INT", "min": 3}, {"attr": "WIL", "min": 3}]

    # v0.13.5 baseline schema: 46 active abilities (+14 new), Patient Opportunist stays shelved
    schema_135 = builder_schema("v0.13.5")
    assert schema_135["ruleset"] == "v0.13.5"
    ids_135 = {ab["id"] for ab in schema_135["class_trees"]["abilities"]}
    assert len(ids_135) == 46
    assert {
        "heavy_impact",
        "lock_down",
        "shield_wall",
        "bind_the_blade",
        "measured_tempo",
        "sand_in_the_eyes",
        "hit_and_run",
        "pinpoint_aim",
        "merciless",
        "circle_the_guard",
        "swift_step",
        "fluid_reserve",
        "disrupting_strike",
        "closing_charge",
    } <= ids_135
    assert "patient_opportunist" not in ids_135
    expected_135 = {
        aid for aid, spec in TREE_ABILITIES.items() if is_ability_in_version(spec, "v0_13_5")
    }
    assert ids_135 == expected_135

    # v0.14.0 baseline schema: 5 active cores (Cleric shelved), 6 tiers, classless Mental Armor,
    # 12 active Wizard T1-T2 combat spells, 9 Wizard utility spells.
    schema_140 = builder_schema("v0.14.0")
    assert schema_140["ruleset"] == "v0.14.0"
    assert len(schema_140["cores"]) == 5
    assert {c["id"] for c in schema_140["cores"]} == {
        "fighter",
        "rogue",
        "barbarian",
        "monk",
        "wizard",
    }
    assert schema_140["class_trees"]["max_tier"] == 6
    classless_ids = {a["id"] for a in schema_140["class_trees"]["classless"]}
    assert classless_ids == {"iron_mind", "clear_mind", "guarded_mind"}
    assert schema_140["spells"]["enabled"] is True
    assert schema_140["spells"]["catalog"] == "v0_14_0"
    assert len(schema_140["spells"]["combat"]) == 12
    assert len(schema_140["spells"]["utility"]) == 9
    assert schema_140["resources"]["sp_attr_costs"] == [0, 1, 3, 7, 15]
    arm_by_name = {a["name"]: a for a in schema_140["armors"]}
    assert arm_by_name["light"]["spell_tax"] == 1
    assert arm_by_name["medium"]["spell_tax"] == 2
    assert arm_by_name["heavy"]["spell_tax"] == 3
    weapons_by_name = {w["name"]: w for w in schema["weapons"]}
    assert "greatsword" in weapons_by_name and weapons_by_name["greatsword"]["two_hand_ok"]
    assert "rapier" in weapons_by_name and weapons_by_name["rapier"]["one_hand_ok"]
    assert "javelin" in weapons_by_name and weapons_by_name["javelin"]["thrown"]["base"] == 4
    assert weapons_by_name["dagger"]["thrown"]["base"] == 3
    assert "precise" in weapons_by_name["dagger"]["thrown"]["properties"]
    assert "greataxe" not in weapons_by_name
    # Earlier preset still retains greataxe and pre-0.13.3 Second Wind wording
    schema_132 = builder_schema("v0.13.2")
    assert schema_132["equipment_table"] == "v0_12_2"
    assert any(w["name"] == "greataxe" for w in schema_132["weapons"])
    fighter_132 = next(c for c in schema_132["cores"] if c["id"] == "fighter")
    assert "+1 escalation" in fighter_132["summary"]
    assert not any("start of your turn" in line for line in fighter_132["details"])
    assert any(m["id"] == "chokepoint" for m in schema["maps"])

    b = get_builtin_build("l1_sample")
    assert b["source"] == "builtin"
    assert "loadouts" in b["build"]

    sc = get_builtin_scenario_spec("party_3v3")
    assert sc["source"] == "builtin"
    assert sc["spec"]["map_text"]
    assert all(c["spawn"] is not None for c in sc["spec"]["combatants"])


def test_preview_character_budgets_prereqs_warnings_and_sandbox() -> None:
    # Legal level-3 Fighter with Tier-1 Great Weapon Training (EP=3+3+1=7 <= 10, AP=1+1=2 <= 3)
    res = preview_character(
        {"name": "Vanguard", "ruleset": "v0.13.3", "build": _sample_fighter_build()}
    )
    assert res["valid"] is True
    assert res["errors"] == []
    assert res["budget"]["ep_spent"] == 7
    assert res["budget"]["ap_spent"] == 2
    assert res["ability_states"]["great_weapon_training"]["status"] == "selected"
    assert res["ability_states"]["interpose"]["status"] == "available"
    assert res["ability_states"]["sweep"]["status"] == "locked"
    assert res["ability_states"]["hold_the_line"]["status"] == "locked"
    assert "main" in res["loadouts"] and "backup" in res["loadouts"]
    # Great Weapon Training grants greatsword reach 2, plus init & oa_cap populated!
    assert res["loadouts"]["main"]["weapon_reach"] == 2
    assert isinstance(res["loadouts"]["main"]["initiative_bonus"], int)
    assert res["loadouts"]["main"]["oa_cap"] is not None

    # Over-budget + unmet prereq: still derives live stats while reporting errors!
    over = _sample_fighter_build(abilities=["hold_the_line"])
    over["attributes"] = {"STR": 5, "AGI": 4, "FIN": 2, "INT": 0, "WIL": 0, "CUN": 0}
    res_over = preview_character({"name": "Over", "ruleset": "v0.13.3", "build": over})
    assert res_over["valid"] is False
    assert any("Expertise" in e for e in res_over["errors"])
    assert any("Hold the Line" in e or "Hard to Shake" in e for e in res_over["errors"])
    assert "main" in res_over["loadouts"]  # live stats still computed!

    # Sandbox / Ignore Budget marks it valid!
    sandbox = dict(over)
    sandbox["budget"] = "ignore"
    res_sb = preview_character({"name": "Boss", "ruleset": "v0.13.3", "build": sandbox})
    assert res_sb["valid"] is True

    # Tactical warning for armor STR shortfall + shield STR threshold
    warn_build = {
        "level": 1,
        "attributes": {"STR": 0, "AGI": 0, "FIN": 0, "INT": 0, "WIL": 0, "CUN": 0},
        "cores": ["fighter"],
        "abilities": [],
        "loadouts": {
            "main": {"weapon": "shortsword", "grip": "one", "off_hand": "shield", "armor": "heavy"}
        },
    }
    res_w = preview_character({"name": "HeavyWeak", "ruleset": "v0.13.3", "build": warn_build})
    assert res_w["valid"] is True
    assert any("Heavy armor requires STR" in w for w in res_w["warnings"])
    assert any("shield" in w.lower() for w in res_w["warnings"])

    # v0.13.4 attribute prerequisite (Trained Guard requires INT 3 or WIL 3) & Duelist +1 movement
    monk_low = {
        "level": 15,
        "attributes": {"STR": 0, "AGI": 2, "FIN": 1, "INT": 2, "WIL": 2, "CUN": 0},
        "cores": ["monk"],
        "abilities": ["ready_poise", "release_the_breath"],
        "loadouts": {"main": {"armor": "none", "weapon": "dagger", "grip": "one"}},
    }
    p_low = preview_character({"name": "MonkLow", "ruleset": "v0.13.4", "build": monk_low})
    assert p_low["ability_states"]["trained_guard"]["status"] == "locked"
    assert "INT 3 or WIL 3" in (p_low["ability_states"]["trained_guard"]["reason"] or "")
    assert "Trained Guard" in p_low["attr_hints"]["INT"]["next_note"]
    assert "Trained Guard" in p_low["attr_hints"]["WIL"]["next_note"]
    monk_ok = {
        **monk_low,
        "attributes": {"STR": 0, "AGI": 2, "FIN": 1, "INT": 0, "WIL": 3, "CUN": 0},
    }
    p_ok = preview_character({"name": "MonkOk", "ruleset": "v0.13.4", "build": monk_ok})
    assert p_ok["ability_states"]["trained_guard"]["status"] == "available"
    duelist_draft = {
        "level": 2,
        "attributes": {"STR": 1, "AGI": 1, "FIN": 1, "INT": 0, "WIL": 0, "CUN": 0},
        "cores": ["rogue"],
        "abilities": ["duelist"],
        "loadouts": {"main": {"armor": "none", "weapon": "rapier", "grip": "one"}},
    }
    p_duel = preview_character({"name": "Fencer", "ruleset": "v0.13.4", "build": duelist_draft})
    assert p_duel["valid"] is True
    assert p_duel["loadouts"]["main"]["duelist_active"] is True
    assert p_duel["loadouts"]["main"]["movement"] == 7
    mov_lines = p_duel["loadouts"]["main"]["explanations"]["movement"]["lines"]
    assert any("Duelist" in line for line in mov_lines)

    # v0.13.5 attr hints & Swift Step + Heavy Impact preview
    barb_draft = {
        "level": 20,
        "attributes": {"STR": 2, "AGI": 1, "FIN": 1, "INT": 0, "WIL": 0, "CUN": 0},
        "cores": ["barbarian", "monk"],
        "abilities": ["tear_free", "heavy_impact", "ready_poise", "swift_step"],
        "loadouts": {"main": {"armor": "light", "weapon": "greatsword", "grip": "two"}},
    }
    p_135 = preview_character({"name": "Crusher", "ruleset": "v0.13.5", "build": barb_draft})
    assert p_135["valid"] is True
    assert "Shield Wall" in p_135["attr_hints"]["STR"]["next_note"]
    assert "Bind the Blade" in p_135["attr_hints"]["FIN"]["next_note"]
    assert "Sand in the Eyes" in p_135["attr_hints"]["CUN"]["next_note"]
    wpn_lines = p_135["loadouts"]["main"]["explanations"]["weapon"]["lines"]
    assert any("Heavy Impact" in line for line in wpn_lines)
    mov_pot = p_135["loadouts"]["main"]["explanations"]["movement"]["potential"]
    assert any("Swift Step" in line for line in mov_pot)

    # v0.14.0 Wizard: 2 free T1 categories, 1st spell/category free, extra combat/utility & SP attrs
    wiz_draft = {
        "level": 1,
        "attributes": {"STR": 0, "AGI": 1, "FIN": 1, "INT": 2, "WIL": 0, "CUN": 0},
        "sp_attributes": {"STR": 0, "AGI": 0, "FIN": 0, "INT": 2, "WIL": 0, "CUN": 0},
        "cores": ["wizard"],
        "abilities": ["basic_blasts", "sustained_wards"],
        "spells": ["fire_bolt", "mage_ward"],
        "utility_spells": ["detect_magic", "light"],
        "loadouts": {"main": {"armor": "none", "weapon": "dagger", "grip": "one"}},
    }
    p_140 = preview_character({"name": "Apprentice", "ruleset": "v0.14.0", "build": wiz_draft})
    assert p_140["valid"] is True, p_140["errors"]
    assert p_140["budget"]["ap_spent"] == 1  # Wizard Core (1 AP) + 2 free T1 categories (0 AP)
    assert p_140["budget"]["free_category_credit"] == 2
    assert p_140["ability_states"]["basic_blasts"]["ap_cost"] == 0
    assert p_140["ability_states"]["close_aoe"]["ap_cost"] == 1  # 3rd T1 cat costs 1 AP
    wiz_one_cat = preview_character(
        {
            "name": "App1",
            "ruleset": "v0.14.0",
            "build": {**wiz_draft, "abilities": ["basic_blasts"]},
        }
    )
    assert wiz_one_cat["ability_states"]["close_aoe"]["ap_cost"] == 0  # 2nd free T1 cat is 0 AP
    assert p_140["budget"]["sp_enabled"] is True
    assert p_140["budget"]["sp_attr_cost"] == 3  # INT SP +2 = 1 + 2 = 3 SP
    assert p_140["budget"]["sp_extra_spell_cost"] == 0  # 1 free spell per unlocked category
    assert p_140["budget"]["sp_utility_cost"] == 2  # detect_magic + light
    assert p_140["budget"]["sp_spent"] == 5
    assert p_140["spell_states"]["fire_bolt"]["status"] == "selected"
    assert p_140["spell_states"]["mage_ward"]["status"] == "selected"
    assert p_140["spell_states"]["burning_hands"]["status"] == "locked"
    assert p_140["spell_states"]["fireball"]["status"] == "locked"
    assert p_140["utility_spell_states"]["detect_magic"]["status"] == "selected"
    assert p_140["utility_spell_states"]["alarm"]["status"] == "available"  # has Abjuration T1
    assert p_140["utility_spell_states"]["minor_illusion"]["status"] == "locked"
    assert "mending" not in p_140["utility_spell_states"]
    lo_card = p_140["loadouts"]["main"]
    assert lo_card["mental_defense"] == 3
    assert lo_card["casting_free_hands"] == 1
    assert "mental_defense" in lo_card["explanations"]
    assert "spell:fire_bolt" in lo_card["explanations"]
    assert "Hold Resilience" in p_140["attr_hints"]["WIL"]["next_note"]

    # Cleric core is rejected under v0.14.0
    cl_prev = preview_character(
        {
            "name": "Cleric",
            "ruleset": "v0.14.0",
            "build": {
                **wiz_draft,
                "cores": ["cleric"],
                "abilities": [],
                "spells": [],
                "utility_spells": [],
            },
        }
    )
    assert cl_prev["valid"] is False
    assert any("Cleric" in e for e in cl_prev["errors"])


def test_library_persistence_slugs_and_character_import_export(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        validate_slug("../escape")
    with pytest.raises(ConfigError):
        validate_slug("Bad Upper")

    lib = CustomLibrary(tmp_path)
    saved = lib.save_character(
        {"name": "Iron Vanguard", "notes": "Reach greatsword", "build": _sample_fighter_build()}
    )
    cid = saved["id"]
    assert cid == "iron_vanguard"
    assert (tmp_path / "characters" / f"{cid}.json").is_file()

    # Reload from disk
    lib2 = CustomLibrary(tmp_path)
    loaded = lib2.get_character(cid)
    assert loaded["name"] == "Iron Vanguard"
    assert loaded["build"]["abilities"] == ["great_weapon_training"]

    # JSON export -> import round-trip
    exported_json = export_character_json(loaded)
    reparsed = parse_imported_character(json.dumps(exported_json), filename="vanguard.json")
    assert reparsed["name"] == "Iron Vanguard"
    assert reparsed["build"] == loaded["build"]

    # TOML export loads cleanly in `sim/` Build.from_toml AND re-imports into library
    toml_text = export_character_toml(loaded)
    sim_build = Build.from_toml(cid, toml_text)
    assert sim_build.level == 6
    assert sim_build.abilities == ("great_weapon_training",)
    reparsed_toml = parse_imported_character(toml_text, filename="iron_vanguard.toml")
    assert reparsed_toml["build"]["abilities"] == ["great_weapon_training"]

    lib2.delete_character(cid)
    assert not lib2.has_character(cid)
    assert not (tmp_path / "characters" / f"{cid}.json").exists()


def test_custom_scenario_zip_export_cover_and_frozen_room(tmp_path: Path) -> None:
    mgr = RoomManager(tmp_path)
    lib = mgr.library

    hero = lib.save_character({"name": "Hero Vanguard", "build": _sample_fighter_build()})
    hid = hero["id"]

    sc_spec: dict[str, Any] = {
        "name": "Barricade Hold",
        "ruleset": "v0.13.3",
        "round_cap": 12,
        "seed": 7,
        "arena": "map",
        "map_name": "barricade",
        "map_text": _sample_map_text(),
        "combatants": [
            {
                "id": "vanguard",
                "team": "party",
                "build": f"custom:{hid}",
                "loadout": "main",
                "spawn": [1, 2],
                "default_controller": "human",
            },
            {
                "id": "raider",
                "team": "foes",
                "build": "l1_sample",
                "loadout": "main",
                "spawn": [6, 2],
                "default_controller": "ai",
                "agent": {"kind": "npc", "profile": "disciplined_2step"},
            },
        ],
        "zones": [{"id": "center", "cells": [[3, 1], [4, 1]]}],
        "objectives": [
            {
                "id": "hold_center",
                "kind": "hold",
                "team": "party",
                "zone": "center",
                "deadline": 6,
                "control": "uncontested",
                "score": "consecutive",
                "rounds": 2,
            }
        ],
    }

    prev = preview_scenario({"spec": sc_spec}, lib)
    assert prev["valid"] is True, prev["errors"]
    assert len(prev["combatants"]) == 2
    assert prev["combatants"][0]["weapon_reach"] == 2

    saved_sc = lib.save_scenario({"name": "Barricade Hold", "spec": sc_spec})
    sid = saved_sc["id"]
    cat = catalog(lib)
    assert any(s["id"] == f"custom:{sid}" for s in cat["custom_scenarios"])
    assert any(c["ref"] == f"custom:{hid}" for c in cat["custom_characters"])

    # Cover overlay preview matches canonical sim cover behind the `==` barricade!
    cov = preview_cover(
        {
            "map_text": _sample_map_text(),
            "ruleset": "v0.13.3",
            "x": 1,
            "y": 2,
            "combatants": [[1, 2], [6, 2]],
        }
    )
    assert "6,2" in cov["cells"] and cov["cells"]["6,2"]["cover"] >= 1

    # Self-contained JSON export bundles `custom:<hid>` and imports into a fresh library!
    sc_json = export_scenario_json(saved_sc, lib)
    assert hid in sc_json["bundled_characters"]
    fresh_lib = CustomLibrary(None)
    parsed_s, bundled = parse_imported_scenario(json.dumps(sc_json))
    for bcid, bdata in bundled.items():
        fresh_lib.save_character(bdata, cid=bcid)
    fresh_s = fresh_lib.save_scenario(parsed_s)
    prev_fresh = preview_scenario(fresh_s, fresh_lib)
    assert prev_fresh["valid"] is True

    # ZIP CLI bundle unzips and loads directly in `sim/` `load_scenario()`!
    sim_sc, _ = scenario_from_match_spec(saved_sc["spec"], lib)
    zip_bytes = export_scenario_zip(sim_sc, {hid})
    extract_dir = tmp_path / "unzipped"
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        assert "scenario.toml" in zf.namelist()
        assert f"builds/{hid}.toml" in zf.namelist()
        zf.extractall(extract_dir)
    loaded_cli_sc = load_scenario(extract_dir / "scenario.toml")
    assert loaded_cli_sc.name == "Barricade Hold"
    assert loaded_cli_sc.combatants[0].build.abilities == ("great_weapon_training",)

    # Create a room referencing `custom:<sid>`, then DELETE both custom character & scenario:
    # frozen room snapshot must still start, replay, and reload cleanly from disk!
    room = mgr.create({"scenario": f"custom:{sid}", "player_id": "p1", "player_name": "Host"})
    assert room.seats["vanguard"].controller == "human"
    assert room.seats["raider"].controller == "ai"

    lib.delete_character(hid)
    lib.delete_scenario(sid)
    assert not lib.has_character(hid) and not lib.has_scenario(sid)

    snap = room.start("p1")
    assert snap["room"]["phase"] == "active"
    editor_remix = room.export_editor_spec()
    assert editor_remix["spec"]["map_text"]

    # Reload room directly from disk without custom library entries present!
    reloaded = Room.load_file(tmp_path / f"{room.room_id}.json", tmp_path)
    assert reloaded.phase == "active"
    assert reloaded.scenario.combatants[0].build.abilities == ("great_weapon_training",)


def test_http_creators_crud_and_spa_routes(tmp_path: Path) -> None:
    mgr = RoomManager(tmp_path)
    server = ArenaHTTPServer(("127.0.0.1", 0), mgr, quiet=True)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    def http_json(
        method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, Any]]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{base}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"} if data else {},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())

    try:
        # SPA deep links serve index.html
        for route in ("/characters", "/characters/test", "/scenarios", "/scenarios/test"):
            with urllib.request.urlopen(f"{base}{route}", timeout=5) as r:
                assert r.status == 200
                assert b"TTriangulaRPG" in r.read()

        # Schema & built-in clone endpoints
        st, schema = http_json("GET", "/api/builder/schema?ruleset=v0.13.3")
        assert st == 200 and schema["ruleset"] == "v0.13.3"
        st, b_clone = http_json("GET", "/api/builds/l1_sample")
        assert st == 200 and b_clone["id"] == "l1_sample"
        st, s_clone = http_json("GET", "/api/scenarios/builtin/party_3v3")
        assert st == 200 and s_clone["spec"]["map_text"]

        # Character Preview, Create, Update, Export, Delete
        st, prev = http_json(
            "POST", "/api/characters/preview", {"name": "A", "build": _sample_fighter_build()}
        )
        assert st == 200 and prev["valid"] is True

        st, created = http_json(
            "POST", "/api/characters", {"name": "Blade", "build": _sample_fighter_build()}
        )
        assert st == 201 and created["id"] == "blade"

        updated_build = _sample_fighter_build(abilities=["interpose"])
        st, updated = http_json(
            "PUT",
            "/api/characters/blade",
            {"name": "Blade v2", "build": updated_build},
        )
        assert st == 200 and updated["name"] == "Blade v2"

        exp_url = f"{base}/api/characters/blade/export?format=toml"
        with urllib.request.urlopen(exp_url, timeout=5) as r:
            assert b"interpose" in r.read()

        # Scenario Create, Cover, Export JSON + ZIP, Launch Room, Delete
        sc_payload = {
            "name": "Quick Skirmish",
            "spec": {
                "ruleset": "v0.13.3",
                "arena": "map",
                "map_text": _sample_map_text(),
                "combatants": [
                    {"id": "a", "team": "party", "build": "custom:blade", "spawn": [1, 1]},
                    {"id": "b", "team": "foes", "build": "l1_sample", "spawn": [6, 3]},
                ],
            },
        }
        st, created_sc = http_json("POST", "/api/scenarios", sc_payload)
        assert st == 201 and created_sc["id"] == "quick_skirmish"

        st, cov = http_json(
            "POST",
            "/api/scenarios/cover",
            {"map_text": _sample_map_text(), "x": 1, "y": 2, "combatants": [[1, 2], [6, 2]]},
        )
        assert st == 200 and "6,2" in cov["cells"]

        zip_url = f"{base}/api/scenarios/quick_skirmish/export?format=zip"
        with urllib.request.urlopen(zip_url, timeout=5) as r:
            zbytes = r.read()
            with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
                assert "scenario.toml" in zf.namelist()
                assert "builds/blade.toml" in zf.namelist()

        st, room = http_json(
            "POST",
            "/api/rooms",
            {"scenario": "custom:quick_skirmish", "player_id": "p1", "player_name": "Host"},
        )
        assert st == 201 and room["room"]["scenario"] == "Quick Skirmish"

        st, spec_remix = http_json("GET", f"/api/rooms/{room['room']['room_id']}/spec")
        assert st == 200 and spec_remix["spec"]["map_text"]

        st, del_sc = http_json("DELETE", "/api/scenarios/quick_skirmish")
        assert st == 200 and del_sc["deleted"] == "quick_skirmish"
        st, del_c = http_json("DELETE", "/api/characters/blade")
        assert st == 200 and del_c["deleted"] == "blade"
    finally:
        server.shutdown()
        server.server_close()
