"""
Canonical status-effect schema for RPG combat (Django API, Nakama runtime, frontend).

All buff/debuff/dot/hot parsing and serialization should go through this module.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

DOT_SECTION_KEYS = (
    "dot",
    "damage_over_time",
    "damageOverTime",
    "bleed",
    "burn",
    "poison",
)

HOT_SECTION_KEYS = (
    "hot",
    "heal_over_time",
    "healOverTime",
    "healing_over_time",
    "healingOverTime",
    "regen",
    "regeneration",
    "hp_regen",
    "hpRegen",
    "health_regeneration",
    "healthRegeneration",
)

CONTROL_KINDS = frozenset({"stun", "root", "silence", "slow", "shield"})

# Fallback when only a bare code arrives (must stay in sync with nakama STATUS_EFFECT_BUILTIN_SPECS).
BUILTIN_EFFECTS: dict[str, dict[str, Any]] = {
    "bleeding": {
        "code": "bleeding",
        "title": "Кровотечение",
        "effect_type": "debuff",
        "target_type": "enemy",
        "base_duration_seconds": 9,
        "tick_interval_seconds": 1.0,
        "max_stacks": 5,
        "effect_payload_json": {
            "dot": {
                "code": "bleeding",
                "power": 3,
                "damage_type": "physical",
                "duration_seconds": 9,
                "tick_seconds": 1,
                "max_stacks": 5,
            }
        },
    },
    "burning": {
        "code": "burning",
        "title": "Горение",
        "effect_type": "debuff",
        "target_type": "enemy",
        "base_duration_seconds": 8,
        "tick_interval_seconds": 1.0,
        "max_stacks": 5,
        "effect_payload_json": {
            "dot": {
                "code": "burning",
                "power": 4,
                "damage_type": "fire",
                "duration_seconds": 8,
                "tick_seconds": 1,
                "max_stacks": 5,
            }
        },
    },
    "poisoned": {
        "code": "poisoned",
        "title": "Отравление",
        "effect_type": "debuff",
        "target_type": "enemy",
        "base_duration_seconds": 12,
        "tick_interval_seconds": 1.5,
        "max_stacks": 4,
        "effect_payload_json": {
            "dot": {
                "code": "poisoned",
                "power": 3,
                "damage_type": "poison",
                "duration_seconds": 12,
                "tick_seconds": 1.5,
                "max_stacks": 4,
            }
        },
    },
}


def _coerce_float(value: Any, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _first_mapping_value(source: dict[str, Any] | None, keys: tuple[str, ...], default: Any = None) -> Any:
    if not isinstance(source, dict):
        return default
    for key in keys:
        if key in source and source[key] not in (None, ""):
            return source[key]
    return default


def _extract_section(payload: dict[str, Any] | None, keys: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}

    for key in keys:
        section = payload.get(key)
        if isinstance(section, dict):
            return section
        if section not in (None, "") and not isinstance(section, dict):
            return {"power": section, "code": key}

    return {}


def _amount_from_section(section: dict[str, Any]) -> float:
    if not section:
        return 0.0
    for key in ("power", "amount", "value", "damage", "hp", "healing", "per_tick", "perTick"):
        amount = _coerce_float(section.get(key), 0.0)
        if amount:
            return amount
    return 0.0


def resolve_effect_payload(spec: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(spec, dict):
        return {}

    nested_payload = spec.get("payload") if isinstance(spec.get("payload"), dict) else {}
    status_effect = nested_payload.get("statusEffect") if isinstance(nested_payload.get("statusEffect"), dict) else None
    template = spec.get("template") if isinstance(spec.get("template"), dict) else None
    effect_template = spec.get("effect") if isinstance(spec.get("effect"), dict) else None

    for candidate in (
        spec.get("effect_payload_json"),
        spec.get("effectPayloadJson"),
        spec.get("effectPayload"),
        status_effect and status_effect.get("effect_payload_json"),
        status_effect and status_effect.get("effectPayloadJson"),
        template and template.get("effect_payload_json"),
        template and template.get("effectPayloadJson"),
        effect_template and effect_template.get("effect_payload_json"),
        effect_template and effect_template.get("effectPayloadJson"),
    ):
        if isinstance(candidate, dict) and candidate:
            return candidate

    return {}


def get_effect_code(spec: dict[str, Any] | None) -> str:
    if not isinstance(spec, dict):
        return ""
    code = _first_mapping_value(
        spec,
        ("status_effect_code", "statusEffectCode", "effect_code", "effectCode", "code"),
        "",
    )
    if code:
        return str(code).strip()

    for nested_key in ("template", "effect"):
        nested = spec.get(nested_key)
        if isinstance(nested, dict):
            nested_code = _first_mapping_value(
                nested,
                ("status_effect_code", "statusEffectCode", "effect_code", "effectCode", "code"),
                "",
            )
            if nested_code:
                return str(nested_code).strip()
    return ""


def get_builtin_effect(code: str) -> dict[str, Any] | None:
    if not code:
        return None
    builtin = BUILTIN_EFFECTS.get(str(code))
    return deepcopy(builtin) if builtin else None


def enrich_status_effect_spec(spec: dict[str, Any] | str | None) -> dict[str, Any]:
    if spec is None:
        return {}
    if isinstance(spec, str):
        code = spec.strip()
        builtin = get_builtin_effect(code)
        return deepcopy(builtin) if builtin else {"code": code, "status_effect_code": code, "statusEffectCode": code}

    if not isinstance(spec, dict):
        return {}

    merged: dict[str, Any] = {}
    template = spec.get("template") if isinstance(spec.get("template"), dict) else None
    if not template and isinstance(spec.get("effect"), dict):
        template = spec["effect"]

    nested = None
    payload_wrapper = spec.get("payload")
    if isinstance(payload_wrapper, dict) and isinstance(payload_wrapper.get("statusEffect"), dict):
        nested = payload_wrapper["statusEffect"]

    if template:
        merged.update(template)
    if nested:
        for key, value in nested.items():
            if merged.get(key) in (None, "", {}, []):
                merged[key] = value
    merged.update(spec)

    payload = resolve_effect_payload(merged)
    if payload:
        merged["effect_payload_json"] = payload
        merged["effectPayloadJson"] = payload

    code = get_effect_code(merged)
    if code and not payload:
        builtin = get_builtin_effect(code)
        if builtin:
            for key, value in builtin.items():
                if merged.get(key) in (None, "", {}, []):
                    merged[key] = value
            payload = resolve_effect_payload(merged)
            if payload:
                merged["effect_payload_json"] = payload
                merged["effectPayloadJson"] = payload

    runtime = resolve_runtime_fields(merged)
    merged["runtime"] = runtime
    merged["runtimeKind"] = runtime["kind"]
    merged["runtime_kind"] = runtime["kind"]
    merged["tickPower"] = runtime["tick_power"]
    merged["tick_power"] = runtime["tick_power"]
    merged["tickIntervalSeconds"] = runtime["tick_interval_seconds"]
    merged["tick_interval_seconds"] = runtime["tick_interval_seconds"]
    merged["guaranteedProc"] = runtime["guaranteed_proc"]
    merged["guaranteed_proc"] = runtime["guaranteed_proc"]
    return merged


def resolve_runtime_fields(spec: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(spec, dict):
        spec = {}

    if isinstance(spec.get("runtime"), dict):
        runtime = spec["runtime"]
        return {
            "code": str(runtime.get("code") or get_effect_code(spec)),
            "kind": str(runtime.get("kind") or "buff"),
            "tick_power": int(runtime.get("tick_power") or runtime.get("tickPower") or 0),
            "tick_interval_seconds": float(runtime.get("tick_interval_seconds") or runtime.get("tickIntervalSeconds") or 0),
            "damage_type": str(runtime.get("damage_type") or runtime.get("damageType") or "physical"),
            "is_periodic": bool(runtime.get("is_periodic") or runtime.get("isPeriodic")),
            "guaranteed_proc": bool(runtime.get("guaranteed_proc") or runtime.get("guaranteedProc")),
            "proc_chance_percent": int(runtime.get("proc_chance_percent") or runtime.get("procChancePercent") or 100),
        }

    payload = resolve_effect_payload(spec)
    code = get_effect_code(spec)
    if code and not payload:
        builtin = get_builtin_effect(code)
        if builtin:
            payload = resolve_effect_payload(builtin)

    dot_section = _extract_section(payload, DOT_SECTION_KEYS)
    hot_section = _extract_section(payload, HOT_SECTION_KEYS)
    dot_amount = _amount_from_section(dot_section)
    hot_amount = _amount_from_section(hot_section)

    kind = str(
        _first_mapping_value(spec if isinstance(spec, dict) else {}, ("runtime_kind", "runtimeKind", "kind", "type"), "")
        or _first_mapping_value(spec if isinstance(spec, dict) else {}, ("effect_type", "effectType"), "")
        or "buff"
    ).lower()

    if dot_amount > 0 and not hot_amount:
        kind = "dot"
    elif hot_amount > 0 and not dot_amount:
        kind = "hot"
    elif payload.get("shield"):
        kind = "shield"
    elif payload.get("stun_seconds") or payload.get("stunSeconds"):
        kind = "stun"
    elif payload.get("root_seconds") or payload.get("rootSeconds"):
        kind = "root"
    elif payload.get("silence_seconds") or payload.get("silenceSeconds"):
        kind = "silence"
    elif payload.get("slow_percent") or payload.get("slowPercent"):
        kind = "slow"

    tick_power = _coerce_float(
        _first_mapping_value(spec if isinstance(spec, dict) else {}, ("tick_power", "tickPower", "power"), 0),
        0.0,
    )
    if kind == "dot":
        tick_power = dot_amount or tick_power or 1.0
    elif kind == "hot":
        tick_power = hot_amount or tick_power or 1.0

    tick_interval = _coerce_float(
        _first_mapping_value(spec if isinstance(spec, dict) else {}, ("tick_interval_seconds", "tickIntervalSeconds"), 0),
        0.0,
    )
    if tick_interval <= 0:
        tick_interval = _coerce_float(
            _first_mapping_value(dot_section or hot_section, ("tick_seconds", "tickSeconds", "tick_interval_seconds", "tickIntervalSeconds"), 0),
            0.0,
        )
    if tick_interval <= 0 and kind in {"dot", "hot"}:
        tick_interval = 1.0

    damage_type = str(
        _first_mapping_value(dot_section or hot_section, ("damage_type", "damageType"), "")
        or _first_mapping_value(spec if isinstance(spec, dict) else {}, ("damage_type", "damageType"), "")
        or ("healing" if kind == "hot" else "physical")
    )

    proc_chance = resolve_proc_chance_percent(spec if isinstance(spec, dict) else {})

    return {
        "code": get_effect_code(spec if isinstance(spec, dict) else {}),
        "kind": kind,
        "tick_power": max(0, int(round(tick_power))) if kind in {"dot", "hot"} else 0,
        "tick_interval_seconds": tick_interval,
        "damage_type": damage_type,
        "is_periodic": kind in {"dot", "hot"},
        "guaranteed_proc": proc_chance >= 100,
        "proc_chance_percent": proc_chance,
    }


def resolve_proc_chance_percent(spec: dict[str, Any] | None) -> int:
    if not isinstance(spec, dict):
        return 100

    raw = _first_mapping_value(
        spec,
        (
            "proc_chance_percent",
            "procChancePercent",
            "chance_percent",
            "chancePercent",
            "application_chance_percent",
            "applicationChancePercent",
        ),
        None,
    )
    if raw is None:
        return 100
    try:
        chance = int(raw)
    except (TypeError, ValueError):
        return 100
    if chance <= 0:
        return 100
    return max(1, min(100, chance))


def should_apply_proc(spec: dict[str, Any] | None, *, roll) -> bool:
    chance = resolve_proc_chance_percent(spec if isinstance(spec, dict) else {})
    if chance >= 100:
        return True
    return bool(roll(chance))


def spec_payload_score(spec: dict[str, Any] | None) -> int:
    if not isinstance(spec, dict):
        return 0
    enriched = enrich_status_effect_spec(spec)
    payload = resolve_effect_payload(enriched)
    score = len(payload) * 2
    runtime = resolve_runtime_fields(enriched)
    if runtime["is_periodic"]:
        score += 40
    if runtime["tick_power"] > 0:
        score += 20 + int(runtime["tick_power"])
    if enriched.get("title"):
        score += 2
    if isinstance(spec.get("effect_payload_json"), dict) and spec["effect_payload_json"]:
        score += 15
    if isinstance(spec.get("effectPayloadJson"), dict) and spec["effectPayloadJson"]:
        score += 15
    return score


def merge_status_effect_specs(*lists: Any) -> list[dict[str, Any]]:
    merged_by_code: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    for raw_list in lists:
        if not isinstance(raw_list, list):
            raw_list = [raw_list] if raw_list else []
        for item in raw_list:
            if not item:
                continue
            spec = enrich_status_effect_spec(item if isinstance(item, dict) else str(item))
            code = get_effect_code(spec)
            key = code or f"__anonymous_{len(order)}"
            existing = merged_by_code.get(key)
            if existing is None:
                merged_by_code[key] = spec
                order.append(key)
                continue
            if spec_payload_score(spec) >= spec_payload_score(existing):
                merged_by_code[key] = spec

    return [merged_by_code[key] for key in order if key in merged_by_code]


def attach_runtime_to_serialized(spec: dict[str, Any]) -> dict[str, Any]:
    enriched = enrich_status_effect_spec(spec)
    return enriched
