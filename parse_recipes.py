"""
parse_recipes.py
Parses Tales of Pirate recipe data from game files for use by the Streamlit dashboard.

Source files:
  - Item names:  Client/scripts/table/iteminfo.txt
  - Recipes:     server/GameServer/resource/script/calculate/variable.lua
  - Blueprints:  server/GameServer/resource/script/calculate/ItemEffect.lua (hardcoded values)
"""

import json
import os
import re
from functools import lru_cache

# ---------------------------------------------------------------------------
# Path configuration
# ---------------------------------------------------------------------------
_BASE_DIR = r"c:\TalesOfPirateDX9"
_ITEMINFO_PATH = os.path.join(_BASE_DIR, "Client", "scripts", "table", "iteminfo.txt")
_VARIABLE_LUA_PATH = os.path.join(
    _BASE_DIR, "server", "GameServer", "resource", "script", "calculate", "variable.lua"
)
_JSON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipes_data.json")
_USE_LOCAL = os.path.exists(_VARIABLE_LUA_PATH)

# ---------------------------------------------------------------------------
# Blueprint constants (derived from ItemEffect.lua)
# ---------------------------------------------------------------------------

# Pool selection probabilities (random 1-100)
BLUEPRINT_POOL_CHANCES = {
    "Manufacturing": {"range": (1, 40), "probability": 0.40, "paper_id": 2300},
    "Crafting":      {"range": (41, 61), "probability": 0.21, "paper_id": 2301},
    "Cooking":       {"range": (62, 100), "probability": 0.39, "paper_id": 2302},
}

# Energy level distributions per blueprint item ID
# Each entry maps to a list of (energy, probability) tuples.
BLUEPRINT_ENERGY_LEVELS = {
    1000: [  # Blurry Blueprint
        (1, 1.00),
    ],
    1001: [  # Encrypted Blueprint
        (2, 0.70),
        (3, 0.25),
        (4, 0.05),
    ],
    1002: [  # Sealed Blueprint
        (4, 0.70),
        (5, 0.25),
        (6, 0.05),
    ],
    1003: [  # Invocation Blueprint
        (6, 0.70),
        (7, 0.25),
        (8, 0.05),
    ],
    8909: [  # Constellation Blueprint (same as 1003)
        (6, 0.70),
        (7, 0.25),
        (8, 0.05),
    ],
}

# Note from the Lua source: for blueprint 1003, energy=8 is blocked when
# the selected pool is Crafting (paper 2301).  We encode that as a special rule.
ENERGY8_BLOCKED_FOR_CRAFTING = {1003, 8909}

# Energy-to-index ranges per profession
ENERGY_RANGES = {
    "Manufacturing": {
        1: (1, 28),
        2: (29, 56),
        3: (57, 84),
        4: (85, 112),
        5: (113, 140),
        6: (141, 168),
        7: (169, 196),
        8: (197, 224),
        9: (225, 252),
        10: (253, 280),
    },
    "Crafting": {
        1: (1, 77),
        2: (78, 166),
        3: (167, 278),
        4: (279, 434),
        5: (435, 596),
        6: (597, 732),
        7: (733, 871),
        8: (895, 902),
    },
    "Cooking": {
        1: (1, 7),
        2: (8, 12),
        3: (13, 17),
        4: (18, 26),
        5: (27, 31),
        6: (32, 36),
        7: (37, 38),
        8: (39, 40),
    },
}


# ---------------------------------------------------------------------------
# JSON fallback loader (for cloud deployment)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_json_data():
    """Load pre-exported recipe data from JSON file."""
    with open(_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Item name parsing
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_item_names() -> dict:
    """
    Parse iteminfo.txt and return a dict mapping item_id (int) -> item_name (str).
    Falls back to JSON when local game files are not available.
    """
    if not _USE_LOCAL:
        return {int(k): v for k, v in _load_json_data()["item_names"].items()}

    items = {}
    with open(_ITEMINFO_PATH, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line or line.startswith("//"):
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            raw_id = parts[0].strip()
            name = parts[1].strip()
            try:
                item_id = int(raw_id)
            except ValueError:
                continue
            items[item_id] = name
    return items


def _resolve_name(item_id: int, names: dict) -> str:
    """Return the item name for an ID, or 'Unknown (ID)' if not found."""
    return names.get(item_id, f"Unknown ({item_id})")


# ---------------------------------------------------------------------------
# Lua recipe table parsing
# ---------------------------------------------------------------------------

# Regex for lines like:
#   Manufacturing[1  ] = {Active = 1, ItemID = 1067, ItemLv = 10, ...}
_RECIPE_LINE_RE = re.compile(
    r"^(\w+)\[\s*(\d+)\s*\]\s*=\s*\{(.+?)\}",
    re.IGNORECASE,
)

# Regex for a single key=value pair inside the braces
_KV_RE = re.compile(r"(\w+)\s*=\s*(\d+)")


def _parse_recipe_table(table_name: str) -> list:
    """
    Parse a Lua recipe table from variable.lua and return a list of raw dicts
    keyed by their Lua index.  Each dict has the Lua field names as keys.
    """
    entries = {}
    target = table_name.lower()
    with open(_VARIABLE_LUA_PATH, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\r\n")
            m = _RECIPE_LINE_RE.match(line.strip())
            if not m:
                continue
            tbl_name = m.group(1)
            if tbl_name.lower() != target:
                continue
            idx = int(m.group(2))
            body = m.group(3)
            fields = {}
            for kv in _KV_RE.finditer(body):
                fields[kv.group(1)] = int(kv.group(2))
            entries[idx] = fields
    return entries


def _build_recipe_list(table_name: str) -> list:
    """
    Build a user-friendly list of recipe dicts for a given table name.
    """
    raw = _parse_recipe_table(table_name)
    names = get_item_names()
    recipes = []
    for idx in sorted(raw.keys()):
        r = raw[idx]
        item_id = r.get("ItemID", 0)
        mat1 = r.get("Material1", 0)
        mat2 = r.get("Material2", 0)
        mat3 = r.get("Material3", 0)
        recipes.append({
            "index": idx,
            "item_id": item_id,
            "item_name": _resolve_name(item_id, names),
            "item_lv": r.get("ItemLv", 0),
            "mat1_id": mat1,
            "mat1_name": _resolve_name(mat1, names),
            "mat2_id": mat2,
            "mat2_name": _resolve_name(mat2, names),
            "mat3_id": mat3,
            "mat3_name": _resolve_name(mat3, names),
            "rad": r.get("Rad", 0),
            "active": r.get("Active", 0),
        })
    return recipes


# ---------------------------------------------------------------------------
# Public recipe accessors (cached)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def get_manufacturing_recipes() -> list:
    """Return the full Manufacturing recipe list."""
    if not _USE_LOCAL:
        return _load_json_data()["manufacturing"]
    return _build_recipe_list("Manufacturing")


@lru_cache(maxsize=1)
def get_crafting_recipes() -> list:
    """Return the full Crafting recipe list."""
    if not _USE_LOCAL:
        return _load_json_data()["crafting"]
    return _build_recipe_list("Crafting")


@lru_cache(maxsize=1)
def get_cooking_recipes() -> list:
    """Return the full Cooking recipe list."""
    if not _USE_LOCAL:
        return _load_json_data()["cooking"]
    return _build_recipe_list("Cooking")


# ---------------------------------------------------------------------------
# Energy range helper
# ---------------------------------------------------------------------------

def get_energy_range(profession: str, energy: int) -> tuple:
    """
    Return (start_index, end_index) for a given profession and energy level.
    Raises KeyError if the profession or energy level is invalid.
    """
    return ENERGY_RANGES[profession][energy]


# ---------------------------------------------------------------------------
# Blueprint analysis
# ---------------------------------------------------------------------------

def _get_recipes_by_profession(profession: str) -> list:
    """Return the recipe list for a profession name."""
    dispatch = {
        "Manufacturing": get_manufacturing_recipes,
        "Crafting": get_crafting_recipes,
        "Cooking": get_cooking_recipes,
    }
    return dispatch[profession]()


def get_recipes_for_blueprint(blueprint_id: int) -> dict:
    """
    For a given blueprint item ID (e.g. 1000, 1001, 1002, 1003, 8909),
    return a dict structured as:

        {
            "Manufacturing": {
                "pool_probability": 0.40,
                "paper_id": 2300,
                "energy_levels": [
                    {
                        "energy": 2,
                        "energy_probability": 0.70,
                        "recipes": [
                            {
                                "index": ...,
                                "item_id": ...,
                                "item_name": ...,
                                "item_lv": ...,
                                "mat1_id": ..., "mat1_name": ...,
                                "mat2_id": ..., "mat2_name": ...,
                                "mat3_id": ..., "mat3_name": ...,
                                "rad": ...,
                                "active": ...,
                                "probability": ...,  # within this energy bracket
                            },
                            ...
                        ]
                    },
                    ...
                ]
            },
            "Crafting": { ... },
            "Cooking":  { ... },
        }

    The ``probability`` field on each recipe is the weighted chance within
    its energy bracket (rad / total_rad for active recipes in that range).
    """
    if blueprint_id not in BLUEPRINT_ENERGY_LEVELS:
        raise ValueError(f"Unknown blueprint ID: {blueprint_id}")

    energy_dist = BLUEPRINT_ENERGY_LEVELS[blueprint_id]
    result = {}

    for prof_name, pool_info in BLUEPRINT_POOL_CHANCES.items():
        all_recipes = _get_recipes_by_profession(prof_name)
        # Build an index lookup for fast access
        recipe_by_idx = {r["index"]: r for r in all_recipes}

        energy_entries = []
        for energy, energy_prob in energy_dist:
            # Special rule: energy 8 is blocked for Crafting with blueprints 1003/8909
            if (
                energy == 8
                and prof_name == "Crafting"
                and blueprint_id in ENERGY8_BLOCKED_FOR_CRAFTING
            ):
                continue

            if energy not in ENERGY_RANGES.get(prof_name, {}):
                continue

            start_idx, end_idx = ENERGY_RANGES[prof_name][energy]

            # Collect active recipes in range
            bracket_recipes = []
            total_rad = 0
            for idx in range(start_idx, end_idx + 1):
                r = recipe_by_idx.get(idx)
                if r and r["active"] == 1:
                    total_rad += r["rad"]
                    bracket_recipes.append(r)

            # Compute per-recipe probability within the bracket
            enriched = []
            for r in bracket_recipes:
                prob = r["rad"] / total_rad if total_rad > 0 else 0.0
                enriched.append({**r, "probability": prob})

            energy_entries.append({
                "energy": energy,
                "energy_probability": energy_prob,
                "recipes": enriched,
            })

        result[prof_name] = {
            "pool_probability": pool_info["probability"],
            "paper_id": pool_info["paper_id"],
            "energy_levels": energy_entries,
        }

    return result


# ---------------------------------------------------------------------------
# Quick self-test when run directly
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Item Names ===")
    names = get_item_names()
    print(f"  Loaded {len(names)} item names.")
    # Show a few samples
    for sample_id in [1, 1067, 2300, 2301, 2302, 1000, 1001, 1002, 1003]:
        print(f"  ID {sample_id}: {names.get(sample_id, 'NOT FOUND')}")

    print()
    mfg = get_manufacturing_recipes()
    print(f"=== Manufacturing: {len(mfg)} recipes ===")
    if mfg:
        r = mfg[0]
        print(f"  First: [{r['index']}] {r['item_name']} (ID {r['item_id']}), "
              f"mats: {r['mat1_name']}, {r['mat2_name']}, {r['mat3_name']}, rad={r['rad']}")

    craft = get_crafting_recipes()
    print(f"=== Crafting: {len(craft)} recipes ===")
    if craft:
        r = craft[0]
        print(f"  First: [{r['index']}] {r['item_name']} (ID {r['item_id']}), "
              f"mats: {r['mat1_name']}, {r['mat2_name']}, {r['mat3_name']}, rad={r['rad']}")

    cook = get_cooking_recipes()
    print(f"=== Cooking: {len(cook)} recipes ===")
    if cook:
        r = cook[0]
        print(f"  First: [{r['index']}] {r['item_name']} (ID {r['item_id']}), "
              f"mats: {r['mat1_name']}, {r['mat2_name']}, {r['mat3_name']}, rad={r['rad']}")

    print()
    print("=== Energy Ranges ===")
    for prof in ["Manufacturing", "Crafting", "Cooking"]:
        print(f"  {prof}:")
        for e, (s, end) in sorted(ENERGY_RANGES[prof].items()):
            print(f"    Energy {e}: indices {s}-{end}")

    print()
    print("=== Blueprint 1001 (Encrypted) ===")
    bp = get_recipes_for_blueprint(1001)
    for prof, data in bp.items():
        print(f"  {prof} (pool prob={data['pool_probability']:.0%}, paper={data['paper_id']}):")
        for el in data["energy_levels"]:
            print(f"    Energy {el['energy']} (prob={el['energy_probability']:.0%}): "
                  f"{len(el['recipes'])} recipes")
            if el["recipes"]:
                top = sorted(el["recipes"], key=lambda x: x["probability"], reverse=True)[:3]
                for t in top:
                    print(f"      - {t['item_name']} (prob={t['probability']:.2%})")
