import random
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .effect_schema import resolve_runtime_fields
from .models import (
    RpgCharacter,
    RpgCharacterStatusEffect,
    RpgEquippedItem,
    RpgInventoryItem,
    RpgInventoryItemStatus,
    RpgInventoryTransaction,
    RpgInventoryTransactionType,
    RpgItemStatusEffectTrigger,
    RpgItemTemplate,
    RpgStatusEffectTemplate,
)


INVENTORY_CAPACITY = 30
MAX_STATUS_TICKS_PER_PASS = 10


def roll_percent(chance_percent):
    try:
        chance = max(0, min(100, int(chance_percent or 0)))
    except (TypeError, ValueError):
        chance = 0
    return chance > 0 and random.randint(1, 100) <= chance


def serialize_status_effect_template(template):
    skill = template.granted_skill
    granted_skill = serialize_granted_skill(skill, template) if skill else None
    runtime = resolve_runtime_fields(
        {
            "code": template.code,
            "effect_type": template.effect_type,
            "effect_payload_json": template.effect_payload_json or {},
            "tick_interval_seconds": template.tick_interval_seconds,
        }
    )
    payload = {
        "id": template.id,
        "code": template.code,
        "title": template.title,
        "description": template.description,
        "effect_type": template.effect_type,
        "effectType": template.effect_type,
        "target_type": template.target_type,
        "targetType": template.target_type,
        "max_level": template.max_level,
        "maxLevel": template.max_level,
        "max_stacks": template.max_stacks,
        "maxStacks": template.max_stacks,
        "base_duration_seconds": template.base_duration_seconds,
        "baseDurationSeconds": template.base_duration_seconds,
        "duration_per_level_seconds": template.duration_per_level_seconds,
        "durationPerLevelSeconds": template.duration_per_level_seconds,
        "extend_duration_chance_percent": template.extend_duration_chance_percent,
        "extendDurationChancePercent": template.extend_duration_chance_percent,
        "level_up_chance_percent": template.level_up_chance_percent,
        "levelUpChancePercent": template.level_up_chance_percent,
        "tick_interval_seconds": template.tick_interval_seconds,
        "tickIntervalSeconds": template.tick_interval_seconds,
        "stat_modifiers_json": template.stat_modifiers_json or {},
        "statModifiersJson": template.stat_modifiers_json or {},
        "effect_payload_json": template.effect_payload_json or {},
        "effectPayloadJson": template.effect_payload_json or {},
        "grants_json": template.grants_json or {},
        "grantsJson": template.grants_json or {},
        "visual_json": template.visual_json or {},
        "visualJson": template.visual_json or {},
        "icon": template.icon,
        "is_default": template.is_default,
        "isDefault": template.is_default,
        "is_active": template.is_active,
        "isActive": template.is_active,
        "sort_order": template.sort_order,
        "sortOrder": template.sort_order,
        "granted_skill": granted_skill,
        "grantedSkill": granted_skill,
        "runtime": runtime,
        "runtime_kind": runtime["kind"],
        "runtimeKind": runtime["kind"],
        "tick_power": runtime["tick_power"],
        "tickPower": runtime["tick_power"],
    }
    return payload


def serialize_granted_skill(skill, template=None):
    if not skill:
        return None

    effect_json = dict(skill.effect_json or {})
    if template:
        effect_json.setdefault("granted_by_status_effect", template.code)

    return {
        "slot_number": int(getattr(template, "skill_slot_number", 4) or 4),
        "slotNumber": int(getattr(template, "skill_slot_number", 4) or 4),
        "code": skill.code,
        "skill_code": skill.code,
        "skillCode": skill.code,
        "skill_title": skill.title,
        "title": skill.title,
        "damage_type": skill.damage_type,
        "target_type": skill.target_type,
        "scaling_stat": skill.scaling_stat,
        "power": skill.power,
        "resource_type": skill.resource_type,
        "resource_cost": skill.resource_cost,
        "cooldown_seconds": skill.cooldown_seconds,
        "cast_time_seconds": skill.cast_time_seconds,
        "range_pixels": skill.range_pixels,
        "effect_json": effect_json,
        "icon": skill.icon or (template.icon if template else ""),
        "animation_key": skill.animation_key,
        "source": "status_effect",
        "status_effect_code": template.code if template else "",
    }


def serialize_active_status_effect(active_effect):
    template = active_effect.template
    now = timezone.now()
    remaining_ms = None
    if active_effect.expires_at:
        remaining_ms = max(0, int((active_effect.expires_at - now).total_seconds() * 1000))

    payload = {
        "id": active_effect.id,
        "code": template.code,
        "status_effect_code": template.code,
        "statusEffectCode": template.code,
        "title": template.title,
        "description": template.description,
        "effect_type": template.effect_type,
        "effectType": template.effect_type,
        "target_type": template.target_type,
        "targetType": template.target_type,
        "level": active_effect.level,
        "stack_count": active_effect.stack_count,
        "stackCount": active_effect.stack_count,
        "source": active_effect.source,
        "started_at": active_effect.started_at.isoformat(),
        "startedAt": active_effect.started_at.isoformat(),
        "expires_at": active_effect.expires_at.isoformat() if active_effect.expires_at else None,
        "expiresAt": active_effect.expires_at.isoformat() if active_effect.expires_at else None,
        "remaining_ms": remaining_ms,
        "remainingMs": remaining_ms,
        "template": serialize_status_effect_template(template),
    }
    payload["effect_payload_json"] = payload["template"]["effect_payload_json"]
    payload["effectPayloadJson"] = payload["template"]["effectPayloadJson"]
    payload["stat_modifiers_json"] = payload["template"]["stat_modifiers_json"]
    payload["statModifiersJson"] = payload["template"]["statModifiersJson"]
    payload["visual_json"] = payload["template"]["visual_json"]
    payload["visualJson"] = payload["template"]["visualJson"]
    payload["tick_interval_seconds"] = payload["template"]["tick_interval_seconds"]
    payload["tickIntervalSeconds"] = payload["template"]["tickIntervalSeconds"]
    return payload


def cleanup_expired_status_effects(character):
    now = timezone.now()
    return character.character_status_effects.filter(expires_at__isnull=False, expires_at__lte=now).delete()[0]


def _coerce_float(value, default=0.0):
    if value in (None, ""):
        return default

    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_tick_datetime(value):
    if not value:
        return None

    if hasattr(value, "tzinfo"):
        parsed = value
    else:
        parsed = parse_datetime(str(value))

    if not parsed:
        return None

    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())

    return parsed


def _extract_tick_amount(payload, keys):
    if not isinstance(payload, dict):
        return 0.0

    for key in keys:
        value = payload.get(key)
        if isinstance(value, dict):
            amount = _coerce_float(
                value.get("amount")
                or value.get("power")
                or value.get("value")
                or value.get("hp")
                or value.get("damage")
                or value.get("healing")
                or value.get("per_tick")
                or value.get("perTick"),
                0.0,
            )
        else:
            amount = _coerce_float(value, 0.0)

        if amount:
            return amount

    return 0.0


def _first_tick_number(payload, keys):
    if not isinstance(payload, dict):
        return 0.0

    for key in keys:
        value = payload.get(key)
        number = _coerce_float(value, 0.0)
        if number:
            return number

    return 0.0


def _get_status_tick_amounts(template):
    runtime = resolve_runtime_fields(
        {
            "code": template.code,
            "effect_type": template.effect_type,
            "effect_payload_json": template.effect_payload_json or {},
            "tick_interval_seconds": template.tick_interval_seconds,
        }
    )
    dot = float(runtime["tick_power"]) if runtime["kind"] == "dot" else 0.0
    hot = float(runtime["tick_power"]) if runtime["kind"] == "hot" else 0.0
    return dot, hot


def _get_status_tick_interval_seconds(template):
    payload = template.effect_payload_json if isinstance(template.effect_payload_json, dict) else {}
    interval = _coerce_float(template.tick_interval_seconds, 0.0)
    if interval > 0:
        return interval

    interval = _first_tick_number(
        payload,
        (
            "tick_interval_seconds",
            "tickIntervalSeconds",
            "tick_seconds",
            "tickSeconds",
        ),
    )
    if interval > 0:
        return interval

    tick_ms = _first_tick_number(payload, ("tick_ms", "tickMs", "tick_interval_ms", "tickIntervalMs"))
    if tick_ms > 0:
        return tick_ms / 1000

    for key in (
        "dot",
        "damage_over_time",
        "damageOverTime",
        "hot",
        "heal_over_time",
        "healOverTime",
        "healing_over_time",
        "healingOverTime",
        "regen",
        "regeneration",
        "hp_regen",
        "hpRegen",
    ):
        section = payload.get(key)
        if not isinstance(section, dict):
            continue

        interval = _first_tick_number(section, ("tick_seconds", "tickSeconds", "tick_interval_seconds", "tickIntervalSeconds"))
        if interval > 0:
            return interval

        tick_ms = _first_tick_number(section, ("tick_ms", "tickMs", "tick_interval_ms", "tickIntervalMs"))
        if tick_ms > 0:
            return tick_ms / 1000

    return 0.0


def _get_status_tick_delta(template, level, stacks, ticks):
    dot_amount, hot_amount = _get_status_tick_amounts(template)
    if not dot_amount and not hot_amount:
        return 0

    multiplier = max(1, int(level or 1)) * max(1, int(stacks or 1))
    hp_delta = 0

    if dot_amount:
        hp_delta -= max(1, int(round(dot_amount * multiplier))) * ticks

    if hot_amount:
        hp_delta += max(1, int(round(hot_amount * multiplier))) * ticks

    return hp_delta


def process_status_effect_ticks(character, *, max_ticks_per_effect=1):
    """
    Periodic damage/heal from active character_status_effects is OWNED BY NAKAMA RUNTIME
    during combat. Django no longer applies retroactive DoT/HoT ticks from these records,
    otherwise damage queues up and lands in one batch on the next API call.

    We still advance `_last_tick_at` for any periodic record so it stops looking "stale"
    and we still apply equipped-item passive ticks below (those are not Nakama-driven).
    """
    now = timezone.now()
    hp_delta = 0

    effects = (
        character.character_status_effects
        .select_related("template")
        .filter(template__is_active=True)
    )

    for active in effects:
        template = active.template
        interval = _get_status_tick_interval_seconds(template)
        if interval <= 0:
            continue

        dot_amount, hot_amount = _get_status_tick_amounts(template)
        if not (dot_amount or hot_amount):
            continue

        source_payload = active.source_payload_json if isinstance(active.source_payload_json, dict) else {}
        last_tick_at = _parse_tick_datetime(
            source_payload.get("_last_tick_at")
            or source_payload.get("last_tick_at")
            or source_payload.get("lastTickAt")
        ) or active.started_at
        nakama_tick_at = _parse_tick_datetime(
            source_payload.get("_nakama_tick_at")
            or source_payload.get("_last_nakama_tick_at")
            or source_payload.get("lastNakamaTickAt")
        )

        if last_tick_at < active.started_at:
            last_tick_at = active.started_at

        # Nakama owns periodic ticks in-world; skip Django damage if Nakama ticked recently.
        if nakama_tick_at and (now - nakama_tick_at).total_seconds() < max(interval * 0.9, 0.25):
            continue

        tick_until = now
        if active.expires_at and active.expires_at < tick_until:
            tick_until = active.expires_at

        if tick_until <= active.started_at:
            continue

        elapsed = (tick_until - last_tick_at).total_seconds()
        ticks = min(max_ticks_per_effect, int(elapsed // interval))
        if ticks <= 0:
            continue

        delta = _get_status_tick_delta(template, active.level, active.stack_count, ticks)
        if not delta:
            continue

        hp_delta += delta
        next_tick_at = last_tick_at + timedelta(seconds=interval * ticks)
        active.source_payload_json = {
            **source_payload,
            "_last_tick_at": next_tick_at.isoformat(),
        }
        active.save(update_fields=["source_payload_json", "updated_at"])

    equipped_slots = (
        RpgEquippedItem.objects
        .filter(character=character, inventory_item__status=RpgInventoryItemStatus.EQUIPPED)
        .select_related("inventory_item", "inventory_item__item")
        .prefetch_related("inventory_item__item__status_effect_links__effect")
    )

    for equipped in equipped_slots:
        inventory_item = equipped.inventory_item
        item_payload = inventory_item.item_payload_json if isinstance(inventory_item.item_payload_json, dict) else {}
        tick_state = item_payload.get("_status_effect_ticks")
        if not isinstance(tick_state, dict):
            tick_state = {}

        changed = False
        for link in inventory_item.item.status_effect_links.all():
            if (
                not link.is_active
                or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                or not link.effect.is_active
            ):
                continue

            template = link.effect
            interval = _get_status_tick_interval_seconds(template)
            if interval <= 0:
                continue

            state_key = f"while_equipped:{link.id}"
            last_tick_at = _parse_tick_datetime(tick_state.get(state_key)) or equipped.equipped_at
            if last_tick_at < equipped.equipped_at:
                last_tick_at = equipped.equipped_at

            elapsed = (now - last_tick_at).total_seconds()
            ticks = min(MAX_STATUS_TICKS_PER_PASS, int(elapsed // interval))
            if ticks <= 0:
                continue

            delta = _get_status_tick_delta(template, link.level, link.stack_count, ticks)
            if not delta:
                continue

            hp_delta += delta
            next_tick_at = last_tick_at + timedelta(seconds=interval * ticks)
            tick_state[state_key] = next_tick_at.isoformat()
            changed = True

        if changed:
            inventory_item.item_payload_json = {
                **item_payload,
                "_status_effect_ticks": tick_state,
            }
            inventory_item.save(update_fields=["item_payload_json", "updated_at"])



    try:
        from .socket_services import get_socketed_gem_inventory_items
        socketed_gems = get_socketed_gem_inventory_items(character).prefetch_related("item__status_effect_links__effect")
    except Exception:
        socketed_gems = []

    for gem_item in socketed_gems:
        item_payload = gem_item.item_payload_json if isinstance(gem_item.item_payload_json, dict) else {}
        tick_state = item_payload.get("_status_effect_ticks")
        if not isinstance(tick_state, dict):
            tick_state = {}

        changed = False
        base_time = gem_item.updated_at or gem_item.acquired_at
        for link in gem_item.item.status_effect_links.all():
            if (
                not link.is_active
                or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                or not link.effect.is_active
            ):
                continue

            template = link.effect
            interval = _get_status_tick_interval_seconds(template)
            if interval <= 0:
                continue

            source_key = f"socket_gem_while_equipped:{link.id}"
            last_tick_at = _parse_tick_datetime(tick_state.get(source_key)) or base_time
            if last_tick_at < base_time:
                last_tick_at = base_time

            elapsed = (now - last_tick_at).total_seconds()
            ticks = min(MAX_STATUS_TICKS_PER_PASS, int(elapsed // interval))
            if ticks <= 0:
                continue

            delta = _get_status_tick_delta(template, link.level, link.stack_count, ticks)
            if not delta:
                continue

            hp_delta += delta
            next_tick_at = last_tick_at + timedelta(seconds=interval * ticks)
            tick_state[source_key] = next_tick_at.isoformat()
            changed = True

        if changed:
            gem_item.item_payload_json = {
                **item_payload,
                "_status_effect_ticks": tick_state,
            }
            gem_item.save(update_fields=["item_payload_json", "updated_at"])

    if hp_delta:
        total_stats = character.build_total_stats()
        max_hp = max(1, int(total_stats.get("max_hp") or 1))
        character.current_hp = max(0, min(max_hp, int(character.current_hp or 0) + hp_delta))
        character.save(update_fields=["current_hp", "updated_at"])

    return hp_delta


def _find_free_slot_index(character):
    used = set(
        character.rpg2_inventory
        .filter(
            status__in=[RpgInventoryItemStatus.ACTIVE, RpgInventoryItemStatus.EQUIPPED],
            slot_index__isnull=False,
        )
        .values_list("slot_index", flat=True)
    )
    for slot_index in range(INVENTORY_CAPACITY):
        if slot_index not in used:
            return slot_index
    return None


def _grant_item(character, item, quantity, description, payload=None):
    quantity = int(quantity or 0)
    if quantity <= 0:
        return {"item": item.code, "added": 0, "not_added": quantity}

    remaining = quantity
    added = 0

    if item.is_stackable:
        stacks = (
            character.rpg2_inventory
            .filter(item=item, status=RpgInventoryItemStatus.ACTIVE)
            .exclude(slot_index__isnull=True)
            .order_by("slot_index", "id")
        )
        for inventory_item in stacks:
            free = int(item.max_stack or 1) - int(inventory_item.quantity or 0)
            if free <= 0:
                continue
            count = min(free, remaining)
            inventory_item.quantity += count
            inventory_item.save(update_fields=["quantity", "updated_at"])
            added += count
            remaining -= count
            if remaining <= 0:
                break

    while remaining > 0:
        slot_index = _find_free_slot_index(character)
        if slot_index is None:
            break

        count = min(int(item.max_stack or 1) if item.is_stackable else 1, remaining)
        inventory_item = RpgInventoryItem.objects.create(
            character=character,
            item=item,
            quantity=count,
            slot_index=slot_index,
            status=RpgInventoryItemStatus.ACTIVE,
        )
        RpgInventoryTransaction.objects.create(
            character=character,
            inventory_item=inventory_item,
            item=item,
            transaction_type=RpgInventoryTransactionType.ADMIN_GRANT,
            quantity=count,
            description=description,
            payload_json=payload or {},
        )
        added += count
        remaining -= count

    return {"item": item.code, "added": added, "not_added": remaining}


def grant_status_effect_rewards(character, template, source="status_effect"):
    grants = template.grants_json if isinstance(template.grants_json, dict) else {}
    result = {
        "items": [],
        "events": [],
        "mobs": [],
    }

    for item_spec in grants.get("items") or []:
        if not isinstance(item_spec, dict):
            continue
        code = str(item_spec.get("code") or item_spec.get("item_code") or "").strip()
        if not code:
            continue
        item = RpgItemTemplate.objects.filter(code=code, is_active=True).first()
        if not item:
            result["items"].append({"item": code, "error": "not_found"})
            continue
        quantity = int(item_spec.get("quantity") or item_spec.get("count") or 1)
        result["items"].append(_grant_item(
            character,
            item,
            quantity,
            f"Выдано эффектом {template.code}",
            {"source": source, "status_effect": template.code},
        ))

    for event_spec in grants.get("events") or []:
        if not isinstance(event_spec, dict):
            continue
        event_type = str(event_spec.get("event_type") or event_spec.get("type") or "").strip()
        target_code = str(event_spec.get("target_code") or event_spec.get("code") or "").strip()
        amount = int(event_spec.get("amount") or 1)
        if not event_type:
            continue
        payload = {
            "event_type": event_type,
            "target_code": target_code,
            "amount": amount,
        }
        try:
            from .quest_services import progress_event
            payload["progress"] = progress_event(
                character=character,
                event_type=event_type,
                target_code=target_code,
                amount=amount,
            )
        except Exception as exc:
            payload["error"] = str(exc)
        result["events"].append(payload)

    for mob_spec in grants.get("mobs") or grants.get("spawn_mobs") or []:
        if isinstance(mob_spec, dict):
            result["mobs"].append(mob_spec)

    return result


@transaction.atomic
def apply_status_effect_to_character(
    character,
    effect_code,
    source="manual",
    source_payload=None,
    force_rewards=False,
    grant_rewards=True,
    level=None,
    stack_count=None,
    duration_seconds=None,
):
    cleanup_expired_status_effects(character)
    template = RpgStatusEffectTemplate.objects.select_for_update().get(code=effect_code, is_active=True)
    now = timezone.now()
    target_level = max(1, min(int(level or 1), int(template.max_level or 1)))
    target_stacks = max(1, min(int(stack_count or 1), int(template.max_stacks or 1)))
    source_payload_dict = source_payload if isinstance(source_payload, dict) else {}

    active, created = RpgCharacterStatusEffect.objects.select_for_update().get_or_create(
        character=character,
        template=template,
        defaults={
            "level": target_level,
            "stack_count": target_stacks,
            "source": source,
            "source_payload_json": source_payload_dict,
            "started_at": now,
        },
    )

    level_before = int(active.level or 1)
    stack_before = int(active.stack_count or 1)
    extended = created
    leveled = False

    if not created:
        if level is not None:
            active.level = max(int(active.level or 1), target_level)

        if stack_count is not None:
            active.stack_count = max(int(active.stack_count or 1), target_stacks)
        elif int(active.stack_count or 1) < int(template.max_stacks or 1):
            active.stack_count = min(int(template.max_stacks or 1), int(active.stack_count or 1) + 1)

        if level is None and int(active.level or 1) < int(template.max_level or 1) and roll_percent(template.level_up_chance_percent):
            active.level = min(int(template.max_level or 1), int(active.level or 1) + 1)
            leveled = active.level != level_before

        extended = roll_percent(template.extend_duration_chance_percent) or active.is_expired

    duration = int(duration_seconds) if duration_seconds is not None else template.build_duration_seconds(active.level)
    if duration > 0 and (created or extended):
        active.expires_at = now + timedelta(seconds=duration)
    elif duration <= 0:
        active.expires_at = None

    previous_payload = active.source_payload_json if isinstance(active.source_payload_json, dict) else {}
    tick_state = {
        key: previous_payload[key]
        for key in ("_last_tick_at", "last_tick_at", "lastTickAt")
        if key in previous_payload
    }

    active.source = source
    active.source_payload_json = {
        **source_payload_dict,
        **tick_state,
    }

    dot_amount, hot_amount = _get_status_tick_amounts(template)
    if dot_amount or hot_amount:
        active.source_payload_json = {
            **active.source_payload_json,
            "_last_tick_at": now.isoformat(),
        }

    active.save()

    rewards = {}
    if grant_rewards and (created or force_rewards):
        rewards = grant_status_effect_rewards(character, template, source=source)

    return {
        "created": created,
        "extended": extended,
        "leveled": leveled,
        "level_before": level_before,
        "level_after": active.level,
        "stack_before": stack_before,
        "stack_after": active.stack_count,
        "effect": serialize_active_status_effect(active),
        "rewards": rewards,
    }


def acknowledge_periodic_status_ticks_from_nakama(character, payload=None):
    """
    Nakama already applied periodic damage/heal via character-resource-delta.
    Advance Django tick timestamps so process_status_effect_ticks does not batch later.
    """
    payload = payload if isinstance(payload, dict) else {}
    effect_code = payload.get("effectCode") or payload.get("effect_code")
    now = timezone.now()

    effects = (
        character.character_status_effects
        .select_related("template")
        .filter(template__is_active=True)
    )

    for active in effects:
        template = active.template
        if effect_code and str(template.code) != str(effect_code):
            continue

        interval = _get_status_tick_interval_seconds(template)
        if interval <= 0:
            continue

        dot_amount, hot_amount = _get_status_tick_amounts(template)
        if not dot_amount and not hot_amount:
            continue

        source_payload = active.source_payload_json if isinstance(active.source_payload_json, dict) else {}
        active.source_payload_json = {
            **source_payload,
            "_last_tick_at": now.isoformat(),
            "_nakama_tick_at": now.isoformat(),
            "_last_nakama_tick_at": now.isoformat(),
        }
        active.save(update_fields=["source_payload_json", "updated_at"])


def get_character_status_payload(character, *, process_ticks=True, max_ticks_per_effect=1):
    if process_ticks:
        process_status_effect_ticks(character, max_ticks_per_effect=max_ticks_per_effect)
    cleanup_expired_status_effects(character)

    effects = (
        character.character_status_effects
        .select_related("template", "template__granted_skill")
        .filter(template__is_active=True)
        .filter(models_q_active_now())
        .order_by("template__effect_type", "template__sort_order", "id")
    )
    return [serialize_active_status_effect(effect) for effect in effects]


def models_q_active_now():
    from django.db import models

    now = timezone.now()
    return models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now)
