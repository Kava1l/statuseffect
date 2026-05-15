import json
import logging
import re

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from .pvp_services import serialize_pvp_state
from .progression import (
    get_level_progress,
    get_profession_level_progress,
    spend_character_stat_point,
    spend_profession_stat_point,
)
from .party_services import can_character_pick_world_drop
from .status_effects import (
    apply_status_effect_to_character,
    get_character_status_payload,
    roll_percent,
    serialize_status_effect_template,
)
from .socket_services import (
    extract_gem_from_socket,
    insert_gem_into_socket,
    serialize_inventory_item_sockets,
    serialize_socket_templates,
    unlock_socket,
)


from .models import (
    RpgCharacter,
    RpgCharacterAppearance,
    RpgCharacterProfession,
    RpgEquippedItem,
    RpgInventoryItem,
    RpgInventoryItemSocket,
    RpgInventoryItemStatus,
    RpgInventoryTransaction,
    RpgInventoryTransactionType,
    RpgItemStatusEffectTrigger,
    RpgItemTemplate,
    RpgProfession,
    RpgStatusEffectTemplate,
    RpgWorldDrop,
)

INVENTORY_CAPACITY = 30
DEFAULT_MAP_ID = "default"
DROP_PICKUP_RADIUS = 72.0

logger = logging.getLogger(__name__)

ACTIVE_INVENTORY_STATUSES = [
    RpgInventoryItemStatus.ACTIVE,
    RpgInventoryItemStatus.EQUIPPED,
]

# Временные эффекты использования по коду предмета. Позже лучше хранить в payload_json.consume_effect.
ITEM_USE_EFFECTS = {
    "small_potion": {
        "hp": 40,
        "message": "Зелье использовано: +HP",
    },
    "bread": {
        "stamina": 15,
        "message": "Хлеб съеден: +выносливость",
    },
}


def _get_active_professions():
    return list(
        RpgProfession.objects
        .filter(is_active=True)
        .order_by("sort_order", "id")
    )


def _get_or_create_character_profession(character, profession):
    progress, _created = RpgCharacterProfession.objects.get_or_create(
        character=character,
        profession=profession,
        defaults={
            "level": 1,
            "total_xp": 0,
            "free_points": 0,
        },
    )
    return progress


def _serialize_profession_progress(progress):
    profession = progress.profession
    bonuses = progress.build_bonuses()
    max_level = int(profession.max_level or 100)

    return {
        "code": profession.code,
        "title": profession.title,
        "description": profession.description or "",
        "level": progress.level,
        "max_level": max_level,
        "total_xp": progress.total_xp,
        "free_points": progress.free_points,
        "level_progress": get_profession_level_progress(
            progress.total_xp,
            max_level=max_level,
        ),
        "stats": {
            "luck": progress.stat_luck,
            "gather_speed": progress.stat_gather_speed,
            "double_loot": progress.stat_double_loot,
        },
        "bonuses": bonuses,
    }


def _serialize_professions(character):
    payload = {
        "free_points": 0,
        "total_free_points": 0,
        "items": [],
    }

    active_professions = _get_active_professions()

    for profession in active_professions:
        progress = _get_or_create_character_profession(character, profession)
        item = _serialize_profession_progress(progress)

        payload[profession.code] = item
        payload["items"].append(item)
        payload["total_free_points"] += int(progress.free_points or 0)

    payload["free_points"] = payload["total_free_points"]

    return payload


def make_nakama_custom_id(user):
    """
    Стабильный ID для Nakama, привязанный к Django user.pk.

    Пример:
    django-1-a1b2c3d4e5f6...
    """
    digest = salted_hmac(
        "nakama-custom-auth",
        str(user.pk),
        secret=settings.SECRET_KEY,
    ).hexdigest()[:32]

    return f"django-{user.pk}-{digest}"


def make_nakama_username(user):
    username = user.get_username() or f"user-{user.pk}"

    # Для безопасности оставим только латиницу, цифры, _ и -
    username = re.sub(r"[^A-Za-z0-9_-]", "-", username)
    username = username.strip("-_")

    if not username:
        username = f"user-{user.pk}"

    return username[:128]


@login_required
@ensure_csrf_cookie
def index(request):
    return render(request, "rpg/index.html")


@login_required
@require_GET
def nakama_auth(request):
    user = request.user

    return JsonResponse(
        {
            "custom_id": make_nakama_custom_id(user),
            "username": make_nakama_username(user),
            "django_user_id": user.pk,
        }
    )


def _json_body(request):
    try:
        if not request.body:
            return {}
        return json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        raise ValidationError("Некорректный JSON.")


def _validation_error_response(error, status=400):
    if hasattr(error, "message_dict"):
        payload = error.message_dict
    elif hasattr(error, "messages"):
        payload = error.messages
    else:
        payload = str(error)

    return JsonResponse(
        {
            "ok": False,
            "error": payload,
        },
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )


def _get_active_character(user):
    return (
        RpgCharacter.objects
        .select_related("appearance")
        .filter(user=user, is_active=True)
        .order_by("id")
        .first()
    )


def _make_default_character_name(user):
    username = user.get_username() or f"user-{user.pk}"
    username = re.sub(r"[^A-Za-zА-Яа-яЁё0-9_-]", "-", username)
    username = username.strip("-_")

    if not username:
        username = f"Hero-{user.pk}"

    base_name = username[:80]
    name = base_name
    counter = 2

    while RpgCharacter.objects.filter(user=user, name=name).exists():
        suffix = f"-{counter}"
        name = f"{base_name[:100 - len(suffix)]}{suffix}"
        counter += 1

    return name


def _get_or_create_active_character(user):
    """
    Главная точка автосоздания RPG2-персонажа.

    Когда Phaser впервые вызывает /api/character/me/, Django проверяет активного
    персонажа. Если его нет — создает базового персонажа для текущего user.
    """

    character = _get_active_character(user)

    if character:
        return character, False

    with transaction.atomic():
        # Повторная проверка внутри транзакции защищает от двойного создания,
        # если фронт почти одновременно дернул статы и инвентарь.
        character = (
            RpgCharacter.objects
            .select_related("appearance")
            .select_for_update()
            .filter(user=user, is_active=True)
            .order_by("id")
            .first()
        )

        if character:
            return character, False

        character = RpgCharacter.objects.create(
            user=user,
            name=_make_default_character_name(user),
            is_active=True,
        )

        return character, True


def _validate_slot_index(slot_index):
    try:
        slot_index = int(slot_index)
    except (TypeError, ValueError):
        raise ValidationError({"slotIndex": "Слот должен быть числом."})

    if slot_index < 0 or slot_index >= INVENTORY_CAPACITY:
        raise ValidationError({"slotIndex": f"Слот должен быть от 0 до {INVENTORY_CAPACITY - 1}."})

    return slot_index


def _parse_float(value, field_name, default=0.0):
    if value is None or value == "":
        return None if default is None else float(default)

    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValidationError({field_name: "Значение должно быть числом."})


def _get_request_map_id(data=None, request=None):
    data = data or {}

    map_id = (
        data.get("mapId")
        or data.get("map_id")
        or (request.GET.get("mapId") if request is not None else None)
        or (request.GET.get("map_id") if request is not None else None)
        or DEFAULT_MAP_ID
    )

    map_id = str(map_id).strip()

    if not map_id:
        map_id = DEFAULT_MAP_ID

    return map_id[:100]


def _drop_is_expired(world_drop):
    return bool(world_drop.expires_at and world_drop.expires_at <= timezone.now())


def _serialize_world_drop(world_drop):
    item = world_drop.item

    return {
        "id": world_drop.id,
        "dropId": str(world_drop.id),
        "mapId": world_drop.map_id,
        "x": world_drop.x,
        "y": world_drop.y,
        "item": {
            "itemId": item.code,
            "quantity": world_drop.quantity,
            "title": item.title,
            "icon": item.icon,
            "spriteKey": item.sprite_key,
            "djangoItem": _serialize_item_template(item),
        },
        "createdAt": world_drop.created_at.isoformat(),
        "payload": world_drop.payload_json or {},
        "payload_json": world_drop.payload_json or {},
    }


def _active_world_drops_queryset(map_id):
    now = timezone.now()

    return (
        RpgWorldDrop.objects
        .filter(map_id=map_id, is_picked=False)
        .filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now))
        .select_related("item")
        .prefetch_related(
            "item__allowed_slots",
            "item__status_effect_links__effect",
            "item__skill_modifiers__skill",
            "item__skill_modifiers__added_status_effect",
            "item__skill_modifiers__added_status_effect__granted_skill",
        )
        .order_by("created_at", "id")
    )


def _get_used_slot_indexes(character):
    return set(
        character.rpg2_inventory
        .filter(status__in=ACTIVE_INVENTORY_STATUSES, slot_index__isnull=False)
        .values_list("slot_index", flat=True)
    )


def _find_free_slot_index(character):
    used_slots = _get_used_slot_indexes(character)

    for slot_index in range(INVENTORY_CAPACITY):
        if slot_index not in used_slots:
            return slot_index

    return None


def _ensure_inventory_slot_indexes(character):
    """
    Старые предметы могли быть созданы через админку без slot_index.
    Перед отдачей API раскладываем такие предметы по свободным слотам.
    """

    used_slots = _get_used_slot_indexes(character)

    inventory_items_without_slot = (
        character.rpg2_inventory
        .filter(status__in=ACTIVE_INVENTORY_STATUSES, slot_index__isnull=True)
        .order_by("acquired_at", "id")
    )

    changed_items = []

    for inventory_item in inventory_items_without_slot:
        free_slot = None

        for slot_index in range(INVENTORY_CAPACITY):
            if slot_index not in used_slots:
                free_slot = slot_index
                break

        if free_slot is None:
            # Инвентарь переполнен. Не удаляем предмет, просто не показываем в сетке.
            break

        inventory_item.slot_index = free_slot
        used_slots.add(free_slot)
        changed_items.append(inventory_item)

    for inventory_item in changed_items:
        inventory_item.save(update_fields=["slot_index", "updated_at"])


def _get_inventory_item_by_slot(character, slot_index):
    return (
        RpgInventoryItem.objects
        .select_related("item", "character")
        .prefetch_related(
            "item__allowed_slots",
            "item__status_effect_links__effect",
            "item__skill_modifiers__skill",
            "item__skill_modifiers__added_status_effect",
            "item__skill_modifiers__added_status_effect__granted_skill",
            "sockets__inserted_gem_inventory_item__item__socket_gem_template__bonuses",
            "sockets__inserted_gem_inventory_item__item__status_effect_links__effect",
        )
        .get(
            character=character,
            slot_index=slot_index,
            status__in=ACTIVE_INVENTORY_STATUSES,
        )
    )


def _decrease_or_delete_inventory_item(inventory_item, quantity):
    if quantity <= 0:
        raise ValidationError({"quantity": "Количество должно быть больше 0."})

    if inventory_item.quantity > quantity:
        inventory_item.quantity -= quantity
        inventory_item.save(update_fields=["quantity", "updated_at"])
        return

    inventory_item.status = RpgInventoryItemStatus.DELETED
    inventory_item.slot_index = None
    inventory_item.save(update_fields=["status", "slot_index", "updated_at"])


def _grant_item_to_character(
    character,
    item,
    quantity,
    transaction_type=RpgInventoryTransactionType.ADMIN_GRANT,
    description="Выдано через Django API",
):
    if quantity <= 0:
        raise ValidationError({"quantity": "Количество должно быть больше 0."})

    remaining = quantity
    added = 0

    if item.is_stackable:
        existing_stacks = (
            character.rpg2_inventory
            .filter(
                item=item,
                status=RpgInventoryItemStatus.ACTIVE,
            )
            .exclude(slot_index__isnull=True)
            .order_by("slot_index", "id")
        )

        for inventory_item in existing_stacks:
            free_in_stack = item.max_stack - inventory_item.quantity

            if free_in_stack <= 0:
                continue

            add_count = min(free_in_stack, remaining)
            inventory_item.quantity += add_count
            inventory_item.save(update_fields=["quantity", "updated_at"])

            added += add_count
            remaining -= add_count

            if remaining <= 0:
                break

    while remaining > 0:
        free_slot = _find_free_slot_index(character)

        if free_slot is None:
            break

        stack_size = min(item.max_stack if item.is_stackable else 1, remaining)

        inventory_item = RpgInventoryItem.objects.create(
            character=character,
            item=item,
            quantity=stack_size,
            slot_index=free_slot,
            status=RpgInventoryItemStatus.ACTIVE,
        )

        RpgInventoryTransaction.objects.create(
            character=character,
            inventory_item=inventory_item,
            item=item,
            transaction_type=transaction_type,
            quantity=stack_size,
            description=description,
        )

        added += stack_size
        remaining -= stack_size

    if added > 0:
        RpgInventoryTransaction.objects.create(
            character=character,
            inventory_item=None,
            item=item,
            transaction_type=transaction_type,
            quantity=added,
            description=f"{description}: итого",
            payload_json={"not_added": remaining},
        )

    return {
        "added": added,
        "not_added": remaining,
    }


def _equip_inventory_item(character, inventory_item, slot_code):
    with transaction.atomic():
        # Если в этом слоте уже что-то было — снимаем.
        current_in_slot = RpgEquippedItem.objects.filter(
            character=character,
            slot_code=slot_code,
        ).first()

        if current_in_slot:
            current_in_slot.delete()

        # Если этот же предмет был надет в другом слоте — снимаем оттуда.
        RpgEquippedItem.objects.filter(
            character=character,
            inventory_item=inventory_item,
        ).delete()

        equipped = RpgEquippedItem.objects.create(
            character=character,
            slot_code=slot_code,
            inventory_item=inventory_item,
        )

        RpgInventoryTransaction.objects.create(
            character=character,
            inventory_item=inventory_item,
            item=inventory_item.item,
            transaction_type=RpgInventoryTransactionType.EQUIP,
            quantity=1,
            description=f"Надет предмет в слот {slot_code}",
        )

    return equipped


def _serialize_item_status_effect_link(link):
    from .effect_schema import enrich_status_effect_spec, resolve_proc_chance_percent

    effect = link.effect
    proc_chance = resolve_proc_chance_percent({"proc_chance_percent": link.proc_chance_percent})

    return enrich_status_effect_spec({
        **serialize_status_effect_template(effect),
        "trigger": link.trigger,
        "trigger_label": link.get_trigger_display(),
        "level": link.level,
        "stack_count": link.stack_count,
        "proc_chance_percent": proc_chance,
        "procChancePercent": proc_chance,
        "duration_seconds": link.duration_seconds,
        "link_is_active": link.is_active,
        "link_sort_order": link.sort_order,
    })


def _serialize_item_skill_modifier(modifier):
    effect = modifier.added_status_effect
    return {
        "id": modifier.id,
        "skill_code": modifier.skill.code,
        "skillCode": modifier.skill.code,
        "skill_title": modifier.skill.title,
        "skillTitle": modifier.skill.title,
        "power_delta": modifier.power_delta,
        "powerDelta": modifier.power_delta,
        "power_multiplier": modifier.power_multiplier,
        "powerMultiplier": modifier.power_multiplier,
        "cooldown_seconds_delta": modifier.cooldown_seconds_delta,
        "cooldownSecondsDelta": modifier.cooldown_seconds_delta,
        "cooldown_multiplier": modifier.cooldown_multiplier,
        "cooldownMultiplier": modifier.cooldown_multiplier,
        "resource_cost_delta": modifier.resource_cost_delta,
        "resourceCostDelta": modifier.resource_cost_delta,
        "resource_cost_multiplier": modifier.resource_cost_multiplier,
        "resourceCostMultiplier": modifier.resource_cost_multiplier,
        "range_pixels_delta": modifier.range_pixels_delta,
        "rangePixelsDelta": modifier.range_pixels_delta,
        "range_multiplier": modifier.range_multiplier,
        "rangeMultiplier": modifier.range_multiplier,
        "effect_json_merge": modifier.effect_json_merge or {},
        "effectJsonMerge": modifier.effect_json_merge or {},
        "added_status_effect": serialize_status_effect_template(effect) if effect and effect.is_active else None,
        "addedStatusEffect": serialize_status_effect_template(effect) if effect and effect.is_active else None,
        "level": modifier.level,
        "stack_count": modifier.stack_count,
        "stackCount": modifier.stack_count,
        "proc_chance_percent": modifier.proc_chance_percent,
        "procChancePercent": modifier.proc_chance_percent,
        "duration_seconds": modifier.duration_seconds,
        "durationSeconds": modifier.duration_seconds,
        "is_active": modifier.is_active,
        "isActive": modifier.is_active,
        "sort_order": modifier.sort_order,
        "sortOrder": modifier.sort_order,
    }


def _serialize_item_template(item):
    status_effect_links = [
        link
        for link in item.status_effect_links.all()
        if link.is_active and link.effect.is_active
    ]
    skill_modifiers = [
        modifier
        for modifier in item.skill_modifiers.all()
        if modifier.is_active and modifier.skill.is_active
    ]

    return {
        "id": item.id,
        "code": item.code,
        "title": item.title,
        "description": item.description,
        "item_type": item.item_type,
        "weapon_type": item.weapon_type,
        "armor_weight": item.armor_weight,
        "rarity": item.rarity,
        "is_equippable": item.is_equippable,
        "is_two_handed": item.uses_both_hands,
        "isTwoHanded": item.uses_both_hands,
        "attack_shape": item.get_attack_shape(),
        "attackShape": item.get_attack_shape(),
        "attack_range_pixels": item.get_attack_range_pixels(),
        "attackRangePixels": item.get_attack_range_pixels(),
        "attack_arc_degrees": item.get_attack_arc_degrees(),
        "attackArcDegrees": item.get_attack_arc_degrees(),
        "attack_radius_pixels": item.get_attack_radius_pixels(),
        "attackRadiusPixels": item.get_attack_radius_pixels(),
        "basic_attack_power": item.basic_attack_power,
        "basicAttackPower": item.basic_attack_power,
        "basic_attack_damage_type": item.basic_attack_damage_type,
        "basicAttackDamageType": item.basic_attack_damage_type,
        "basic_attack_scaling_stat": item.basic_attack_scaling_stat,
        "basicAttackScalingStat": item.basic_attack_scaling_stat,
        "basic_attack_scaling_multiplier": item.basic_attack_scaling_multiplier,
        "basicAttackScalingMultiplier": item.basic_attack_scaling_multiplier,
        "basic_attack_cooldown_seconds": item.basic_attack_cooldown_seconds,
        "basicAttackCooldownSeconds": item.basic_attack_cooldown_seconds,
        "projectile_speed_pixels": item.get_projectile_speed_pixels(),
        "projectileSpeedPixels": item.get_projectile_speed_pixels(),
        "projectile_size_pixels": item.get_projectile_size_pixels(),
        "projectileSizePixels": item.get_projectile_size_pixels(),
        "weapon_animation_key": item.get_weapon_animation_key(),
        "weaponAnimationKey": item.get_weapon_animation_key(),
        "is_usable": item.is_usable,
        "is_stackable": item.is_stackable,
        "max_stack": item.max_stack,
        "base_damage_min": item.base_damage_min,
        "base_damage_max": item.base_damage_max,
        "base_armor": item.base_armor,
        "required_level": item.required_level,
        "required_strength": item.required_strength,
        "required_agility": item.required_agility,
        "required_intelligence": item.required_intelligence,
        "required_vitality": item.required_vitality,
        "required_wisdom": item.required_wisdom,
        "required_luck": item.required_luck,
        "bonus_strength": item.bonus_strength,
        "bonus_agility": item.bonus_agility,
        "bonus_intelligence": item.bonus_intelligence,
        "bonus_vitality": item.bonus_vitality,
        "bonus_wisdom": item.bonus_wisdom,
        "bonus_luck": item.bonus_luck,
        "bonus_max_hp": item.bonus_max_hp,
        "bonus_max_mana": item.bonus_max_mana,
        "bonus_max_stamina": item.bonus_max_stamina,
        "bonus_attack_power": item.bonus_attack_power,
        "bonus_magic_power": item.bonus_magic_power,
        "bonus_defense": item.bonus_defense,
        "bonus_resistance": item.bonus_resistance,
        "bonus_speed": item.bonus_speed,
        "bonus_crit_chance": item.bonus_crit_chance,
        "bonus_dodge_chance": item.bonus_dodge_chance,
        "icon": item.icon,
        "sprite_key": item.sprite_key,
        "payload_json": item.payload_json or {},
        "allowed_slots": list(item.allowed_slots.values_list("slot_code", flat=True)),
        "socket_templates": serialize_socket_templates(item),
        "socketTemplates": serialize_socket_templates(item),
        "socket_gem_template": None,
        "socketGemTemplate": None,
        "status_effects": [
            _serialize_item_status_effect_link(link)
            for link in status_effect_links
        ],
        "skill_modifiers": [
            _serialize_item_skill_modifier(modifier)
            for modifier in skill_modifiers
        ],
        "skillModifiers": [
            _serialize_item_skill_modifier(modifier)
            for modifier in skill_modifiers
        ],
    }


def _serialize_inventory_item(inventory_item):
    item = inventory_item.item

    return {
        "id": inventory_item.id,
        "quantity": inventory_item.quantity,
        "slot_index": inventory_item.slot_index,
        "status": inventory_item.status,
        "durability_current": inventory_item.durability_current,
        "durability_max": inventory_item.durability_max,
        "bound_to_character": inventory_item.bound_to_character,
        "item_payload_json": inventory_item.item_payload_json,
        "acquired_at": inventory_item.acquired_at.isoformat(),
        "sockets": serialize_inventory_item_sockets(inventory_item),
        "item": _serialize_item_template(item),
    }


def _serialize_equipped_item(equipped_item):
    return {
        "id": equipped_item.id,
        "slot_code": equipped_item.slot_code,
        "inventory_item_id": equipped_item.inventory_item_id,
        "equipped_at": equipped_item.equipped_at.isoformat(),
        "sockets": serialize_inventory_item_sockets(equipped_item.inventory_item),
        "item": _serialize_item_template(equipped_item.inventory_item.item),
    }



def _serialize_appearance(appearance):
    if not appearance:
        return None

    return {
        "code": appearance.code,
        "title": appearance.title,
        "previewImage": appearance.preview_image,
        "preview_image": appearance.preview_image,

        "atlasKey": appearance.atlas_key,
        "atlas_key": appearance.atlas_key,

        "atlasJson": appearance.atlas_json,
        "atlas_json": appearance.atlas_json,

        "atlasBasePath": appearance.atlas_base_path,
        "atlas_base_path": appearance.atlas_base_path,

        "defaultFrame": appearance.default_frame,
        "default_frame": appearance.default_frame,

        "animations": appearance.animations_json or {},
        "animationsJson": appearance.animations_json or {},
        "animations_json": appearance.animations_json or {},

        "width": appearance.width,
        "height": appearance.height,
    }

def _serialize_character(character):
    _ensure_inventory_slot_indexes(character)

    inventory = (
        character.rpg2_inventory
        .filter(status__in=ACTIVE_INVENTORY_STATUSES)
        .select_related("item")
        .prefetch_related(
            "item__allowed_slots",
            "item__status_effect_links__effect",
            "item__skill_modifiers__skill",
            "item__skill_modifiers__added_status_effect",
            "item__skill_modifiers__added_status_effect__granted_skill",
            "sockets__inserted_gem_inventory_item__item__socket_gem_template__bonuses",
            "sockets__inserted_gem_inventory_item__item__status_effect_links__effect",
        )
        .order_by("slot_index", "acquired_at", "id")
    )

    equipped_items = (
        character.rpg2_equipped_items
        .select_related("inventory_item__item")
        .prefetch_related(
            "inventory_item__item__allowed_slots",
            "inventory_item__item__status_effect_links__effect",
            "inventory_item__item__skill_modifiers__skill",
            "inventory_item__item__skill_modifiers__added_status_effect",
            "inventory_item__item__skill_modifiers__added_status_effect__granted_skill",
            "inventory_item__sockets__inserted_gem_inventory_item__item__socket_gem_template__bonuses",
            "inventory_item__sockets__inserted_gem_inventory_item__item__status_effect_links__effect",
        )
        .all()
    )

    professions_payload = _serialize_professions(character)

    return {
        "id": character.id,
        "name": character.name,

        "appearance": _serialize_appearance(character.appearance),
        "appearanceCode": character.appearance.code if character.appearance_id else "",
        "appearance_code": character.appearance.code if character.appearance_id else "",
        "needsAppearanceSelection": character.appearance_id is None,
        "needs_appearance_selection": character.appearance_id is None,

        "level": character.level,
        "total_xp": character.total_xp,
        "free_stat_points": character.free_stat_points,
        "level_progress": get_level_progress(character.total_xp),
        "base_stats": {
            "strength": character.base_strength,
            "agility": character.base_agility,
            "intelligence": character.base_intelligence,
            "vitality": character.base_vitality,
            "wisdom": character.base_wisdom,
            "luck": character.base_luck,
        },
        "resources": {
            "current_hp": character.current_hp,
            "current_mana": character.current_mana,
            "current_stamina": character.current_stamina,
        },
        "total_stats": character.build_total_stats(),
        "basic_attack_profile": character.get_basic_attack_profile(),
        "basicAttackProfile": character.get_basic_attack_profile(),
        "active_weapon_skills": character.get_active_weapon_skills(),
        "basic_attack_status_effects_on_hit": character.get_basic_attack_status_effects_on_hit(),
        "equipped_status_effects": character.get_equipped_status_effects(),
        "active_status_effects": get_character_status_payload(character),
        "professions": professions_payload,
        "pvp": serialize_pvp_state(character),
        "inventory_capacity": INVENTORY_CAPACITY,
        "inventory": [_serialize_inventory_item(item) for item in inventory],
        "equipped_items": [_serialize_equipped_item(item) for item in equipped_items],
    }


@login_required
@require_GET
def character_me(request):
    """
    Получить активного RPG2-персонажа текущего пользователя.

    Если персонажа еще нет, он создается автоматически при первом заходе в игру.
    """

    character, created = _get_or_create_active_character(request.user)

    return JsonResponse(
        {
            "ok": True,
            "has_character": True,
            "created": created,
            "needsAppearanceSelection": character.appearance_id is None,
            "needs_appearance_selection": character.appearance_id is None,
            "character": _serialize_character(character),
        },
        json_dumps_params={"ensure_ascii": False},
    )


@login_required
@require_GET
def status_effect_catalog(request):
    effect_type = str(request.GET.get("type") or "").strip().lower()
    queryset = (
        RpgStatusEffectTemplate.objects
        .select_related("granted_skill")
        .filter(is_active=True)
        .order_by("effect_type", "sort_order", "code")
    )

    if effect_type in {"buff", "debuff"}:
        queryset = queryset.filter(effect_type=effect_type)

    return JsonResponse(
        {
            "ok": True,
            "effects": [serialize_status_effect_template(effect) for effect in queryset],
        },
        json_dumps_params={"ensure_ascii": False},
    )


@login_required
@require_GET
def character_status_effects(request):
    character, _created = _get_or_create_active_character(request.user)

    return JsonResponse(
        {
            "ok": True,
            "active_status_effects": get_character_status_payload(character),
            "active_weapon_skills": character.get_active_weapon_skills(),
            "basic_attack_profile": character.get_basic_attack_profile(),
            "basicAttackProfile": character.get_basic_attack_profile(),
            "total_stats": character.build_total_stats(),
        },
        json_dumps_params={"ensure_ascii": False},
    )


@login_required
@require_POST
def dev_apply_status_effect(request):
    try:
        data = _json_body(request)
        effect_code = str(data.get("code") or data.get("effectCode") or "").strip()

        if not effect_code:
            raise ValidationError({"code": "Передай код баффа/дебаффа."})

        character, _created = _get_or_create_active_character(request.user)
        result = apply_status_effect_to_character(
            character,
            effect_code,
            source="dev_api",
            source_payload=data,
            force_rewards=bool(data.get("forceRewards") or data.get("force_rewards")),
        )

        return JsonResponse(
            {
                "ok": True,
                "result": result,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )
    except RpgStatusEffectTemplate.DoesNotExist:
        return JsonResponse(
            {"ok": False, "error": "Эффект не найден."},
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)

@login_required
@require_POST
def spend_profession_point(request):
    """
    Потратить 1 очко конкретной профессии в один из её статов.

    JSON:
    {
        "profession": "woodcutting",
        "stat": "luck"
    }

    stat:
    - luck
    - gather_speed
    - double_loot
    """
    try:
        data = _json_body(request)

        profession_code = str(data.get("profession") or "").strip().lower()
        stat_code = str(data.get("stat") or "").strip().lower()

        if not profession_code:
            raise ValidationError({"profession": "Передай код профессии."})

        if not stat_code:
            raise ValidationError({"stat": "Передай стат профессии."})

        character, _created = _get_or_create_active_character(request.user)

        with transaction.atomic():
            profession = RpgProfession.objects.select_for_update().get(
                code=profession_code,
                is_active=True,
            )

            progress = RpgCharacterProfession.objects.select_for_update().get(
                character=character,
                profession=profession,
            )

            result = spend_profession_stat_point(progress, stat_code, save=True)

        return JsonResponse(
            {
                "ok": True,
                "message": f"{profession.title}: стат профессии улучшен.",
                "result": result,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgProfession.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Профессия не найдена.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except RpgCharacterProfession.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Прогресс профессии не найден. Открой персонажа заново.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


def _serialize_character_stats(character):
    active_status_effects = get_character_status_payload(character)
    total_stats = character.build_total_stats()

    current_hp = character.current_hp
    current_mana = character.current_mana
    current_stamina = character.current_stamina

    max_hp = total_stats["max_hp"]
    max_mana = total_stats["max_mana"]
    max_stamina = total_stats["max_stamina"]

    # Возвращаем и snake_case, и camelCase, и короткие hp/mana/stamina.
    # Так фронт переживет разные варианты типов CharacterStats.
    return {
        "character_id": character.id,
        "characterId": character.id,
        "name": character.name,
        "level": character.level,
        "total_xp": character.total_xp,
        "free_stat_points": character.free_stat_points,
        "level_progress": get_level_progress(character.total_xp),

        "current_hp": current_hp,
        "current_mana": current_mana,
        "current_stamina": current_stamina,
        "max_hp": max_hp,
        "max_mana": max_mana,
        "max_stamina": max_stamina,

        "currentHp": current_hp,
        "currentMana": current_mana,
        "currentStamina": current_stamina,
        "maxHp": max_hp,
        "maxMana": max_mana,
        "maxStamina": max_stamina,

        "hp": current_hp,
        "mana": current_mana,
        "stamina": current_stamina,

        "strength": total_stats["strength"],
        "agility": total_stats["agility"],
        "intelligence": total_stats["intelligence"],
        "vitality": total_stats["vitality"],
        "wisdom": total_stats["wisdom"],
        "luck": total_stats["luck"],
        "attack_power": total_stats["attack_power"],
        "magic_power": total_stats["magic_power"],
        "defense": total_stats["defense"],
        "resistance": total_stats["resistance"],
        "speed": total_stats["speed"],
        "crit_chance": total_stats["crit_chance"],
        "dodge_chance": total_stats["dodge_chance"],

        "total_stats": total_stats,
        "active_status_effects": active_status_effects,
        "equipped_status_effects": character.get_equipped_status_effects(),
        "base_stats": {
            "strength": character.base_strength,
            "agility": character.base_agility,
            "intelligence": character.base_intelligence,
            "vitality": character.base_vitality,
            "wisdom": character.base_wisdom,
            "luck": character.base_luck,
        },
        "resources": {
            "current_hp": current_hp,
            "current_mana": current_mana,
            "current_stamina": current_stamina,
        },
        "pvp": serialize_pvp_state(character),
    }


@login_required
@require_GET
def character_stats(request):
    character, created = _get_or_create_active_character(request.user)

    return JsonResponse(
        {
            "ok": True,
            "created": created,
            "stats": _serialize_character_stats(character),
            "character": _serialize_character(character),
        },
        json_dumps_params={"ensure_ascii": False},
    )

@login_required
@require_POST
def spend_stat_point(request):
    """
    Потратить 1 свободное очко характеристики.

    JSON:
    {
        "stat": "strength"
    }

    Доступные stat:
    strength, agility, intelligence, vitality, wisdom, luck
    """

    base_character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        stat_code = data.get("stat") or data.get("statCode") or data.get("stat_code")

        if not stat_code:
            raise ValidationError({"stat": "Передай характеристику."})

        with transaction.atomic():
            character = RpgCharacter.objects.select_for_update().get(
                id=base_character.id,
                user=request.user,
                is_active=True,
            )

            result = spend_character_stat_point(character, stat_code, save=True)

        return JsonResponse(
            {
                "ok": True,
                "result": result,
                "stats": _serialize_character_stats(character),
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgCharacter.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Активный персонаж не найден.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)
        
@login_required
@require_POST
def character_stats_dev_change(request):
    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        total_stats = character.build_total_stats()

        if data.get("restoreAll"):
            character.current_hp = total_stats["max_hp"]
            character.current_mana = total_stats["max_mana"]
            character.current_stamina = total_stats["max_stamina"]
        else:
            hp_delta = int(data.get("hpDelta", 0) or 0)
            mana_delta = int(data.get("manaDelta", 0) or 0)
            stamina_delta = int(data.get("staminaDelta", 0) or 0)

            character.current_hp = min(total_stats["max_hp"], max(0, character.current_hp + hp_delta))
            character.current_mana = min(total_stats["max_mana"], max(0, character.current_mana + mana_delta))
            character.current_stamina = min(total_stats["max_stamina"], max(0, character.current_stamina + stamina_delta))

        character.save(update_fields=["current_hp", "current_mana", "current_stamina", "updated_at"])

        return JsonResponse(
            {
                "ok": True,
                "stats": _serialize_character_stats(character),
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except (TypeError, ValueError):
        return JsonResponse(
            {
                "ok": False,
                "error": "Дельты статов должны быть числами.",
            },
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_POST
def equip_item(request):
    """
    Надеть предмет из инвентаря.

    JSON:
    {
        "inventory_item_id": 1,
        "slot_code": "main_hand"
    }

    Важно:
    - POST защищен стандартным CSRF Django.
    - Для Phaser позже добавим отправку X-CSRFToken.
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        inventory_item_id = data.get("inventory_item_id")
        slot_code = data.get("slot_code")

        if not inventory_item_id:
            raise ValidationError({"inventory_item_id": "Передай inventory_item_id."})

        if not slot_code:
            raise ValidationError({"slot_code": "Передай slot_code."})

        inventory_item = (
            RpgInventoryItem.objects
            .select_related("item", "character")
            .prefetch_related("item__allowed_slots")
            .get(
                id=inventory_item_id,
                character=character,
            )
        )

        with transaction.atomic():
            # Если в этом слоте уже что-то было — снимаем.
            current_in_slot = RpgEquippedItem.objects.filter(
                character=character,
                slot_code=slot_code,
            ).first()

            if current_in_slot:
                current_in_slot.delete()

            # Если этот же предмет был надет в другом слоте — снимаем оттуда.
            RpgEquippedItem.objects.filter(
                character=character,
                inventory_item=inventory_item,
            ).delete()

            equipped = RpgEquippedItem.objects.create(
                character=character,
                slot_code=slot_code,
                inventory_item=inventory_item,
            )

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=inventory_item,
                item=inventory_item.item,
                transaction_type=RpgInventoryTransactionType.EQUIP,
                quantity=1,
                description=f"Надет предмет в слот {slot_code}",
            )

        return JsonResponse(
            {
                "ok": True,
                "equipped_item": _serialize_equipped_item(equipped),
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Предмет не найден в инвентаре активного персонажа.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_POST
def unequip_item(request):
    """
    Снять предмет из слота.

    JSON:
    {
        "slot_code": "main_hand"
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        slot_code = data.get("slot_code")

        if not slot_code:
            raise ValidationError({"slot_code": "Передай slot_code."})

        equipped = RpgEquippedItem.objects.select_related("inventory_item__item").filter(
            character=character,
            slot_code=slot_code,
        ).first()

        if not equipped:
            return JsonResponse(
                {
                    "ok": False,
                    "error": "В этом слоте ничего не надето.",
                },
                status=404,
                json_dumps_params={"ensure_ascii": False},
            )

        inventory_item = equipped.inventory_item
        item = inventory_item.item

        with transaction.atomic():
            equipped.delete()

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=inventory_item,
                item=item,
                transaction_type=RpgInventoryTransactionType.UNEQUIP,
                quantity=1,
                description=f"Снят предмет из слота {slot_code}",
            )

        return JsonResponse(
            {
                "ok": True,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_POST
def move_item(request):
    """
    Переместить предмет в другой слот инвентаря.

    JSON:
    {
        "fromSlot": 0,
        "toSlot": 5
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        from_slot = _validate_slot_index(data.get("fromSlot"))
        to_slot = _validate_slot_index(data.get("toSlot"))

        if from_slot == to_slot:
            return JsonResponse(
                {
                    "ok": True,
                    "character": _serialize_character(character),
                },
                json_dumps_params={"ensure_ascii": False},
            )

        with transaction.atomic():
            from_item = _get_inventory_item_by_slot(character, from_slot)

            to_item = (
                RpgInventoryItem.objects
                .select_related("item", "character")
                .filter(
                    character=character,
                    slot_index=to_slot,
                    status__in=ACTIVE_INVENTORY_STATUSES,
                )
                .first()
            )

            if to_item:
                # Временный null нужен, чтобы не нарушить unique constraint.
                to_item.slot_index = None
                to_item.save(update_fields=["slot_index", "updated_at"])

                from_item.slot_index = to_slot
                from_item.save(update_fields=["slot_index", "updated_at"])

                to_item.slot_index = from_slot
                to_item.save(update_fields=["slot_index", "updated_at"])
            else:
                from_item.slot_index = to_slot
                from_item.save(update_fields=["slot_index", "updated_at"])

        return JsonResponse(
            {
                "ok": True,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "В исходном слоте нет предмета.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_POST
def use_item(request):
    """
    Использовать предмет из инвентаря.

    JSON:
    {
        "slotIndex": 0,
        "slot_code": "main_hand"  // опционально для экипировки
    }

    Логика:
    - экипируемый предмет надевается в первый разрешенный слот;
    - предмет с галочкой is_usable применяет consume_effect/status effects;
    - тип предмета больше не решает, можно ли его использовать.
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        slot_index = _validate_slot_index(data.get("slotIndex"))
        inventory_item = _get_inventory_item_by_slot(character, slot_index)
        item = inventory_item.item

        if item.is_equippable:
            slot_code = data.get("slot_code")

            if not slot_code:
                slot_code = (
                    item.allowed_slots
                    .order_by("slot_code")
                    .values_list("slot_code", flat=True)
                    .first()
                )

            if not slot_code:
                raise ValidationError("У предмета нет разрешенных слотов экипировки.")

            equipped = _equip_inventory_item(character, inventory_item, slot_code)

            return JsonResponse(
                {
                    "ok": True,
                    "usedItemId": item.code,
                    "equipped_item": _serialize_equipped_item(equipped),
                    "character": _serialize_character(character),
                },
                json_dumps_params={"ensure_ascii": False},
            )

        if not item.is_usable:
            raise ValidationError("Этот предмет нельзя использовать: у него выключена галочка «Можно использовать».")

        selected_effect_links = list(
            item.status_effect_links
            .select_related("effect")
            .filter(
                trigger=RpgItemStatusEffectTrigger.ON_USE,
                is_active=True,
                effect__is_active=True,
            )
            .order_by("sort_order", "id")
        )

        effect = ITEM_USE_EFFECTS.get(item.code)

        if not effect:
            effect = item.payload_json.get("consume_effect") if isinstance(item.payload_json, dict) else None

        if not effect and not selected_effect_links:
            raise ValidationError("Для этого используемого предмета не задан эффект.")

        applied_status_result = None

        with transaction.atomic():
            total_stats = character.build_total_stats()
            update_fields = []

            effect = effect or {}

            if effect.get("hp"):
                character.current_hp = min(
                    total_stats["max_hp"],
                    character.current_hp + int(effect["hp"]),
                )
                update_fields.append("current_hp")

            if effect.get("mana"):
                character.current_mana = min(
                    total_stats["max_mana"],
                    character.current_mana + int(effect["mana"]),
                )
                update_fields.append("current_mana")

            if effect.get("stamina"):
                character.current_stamina = min(
                    total_stats["max_stamina"],
                    character.current_stamina + int(effect["stamina"]),
                )
                update_fields.append("current_stamina")

            if update_fields:
                character.save(update_fields=update_fields + ["updated_at"])

            status_codes = effect.get("status_effects") or effect.get("statusEffects") or []
            if isinstance(status_codes, str):
                status_codes = [status_codes]
            elif not isinstance(status_codes, list):
                status_codes = []
            single_status_code = effect.get("status_effect") or effect.get("statusEffect") or effect.get("status_effect_code")
            if single_status_code:
                status_codes = [single_status_code] + status_codes

            applied_statuses = []
            for status_code in status_codes:
                status_code = str(status_code or "").strip()
                if not status_code:
                    continue
                applied_statuses.append(apply_status_effect_to_character(
                    character,
                    status_code,
                    source="consume_item",
                    source_payload={"item_code": item.code, "effect": effect},
                ))

            for link in selected_effect_links:
                if not roll_percent(link.proc_chance_percent):
                    continue

                applied_statuses.append(apply_status_effect_to_character(
                    character,
                    link.effect.code,
                    source="consume_item",
                    source_payload={
                        "item_code": item.code,
                        "item_effect_link_id": link.id,
                        "trigger": link.trigger,
                    },
                    level=link.level,
                    stack_count=link.stack_count,
                    duration_seconds=link.duration_seconds,
                ))
            if applied_statuses:
                applied_status_result = applied_statuses

            _decrease_or_delete_inventory_item(inventory_item, 1)

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=inventory_item,
                item=item,
                transaction_type=RpgInventoryTransactionType.CONSUME,
                quantity=1,
                description=str(effect.get("message", "Предмет использован")),
                payload_json={
                    **effect,
                    "selected_status_effects": [
                        {
                            "code": link.effect.code,
                            "level": link.level,
                            "stack_count": link.stack_count,
                            "proc_chance_percent": link.proc_chance_percent,
                            "duration_seconds": link.duration_seconds,
                        }
                        for link in selected_effect_links
                    ],
                },
            )

        return JsonResponse(
            {
                "ok": True,
                "usedItemId": item.code,
                "message": effect.get("message", "Предмет использован"),
                "applied_status_effects": applied_status_result or [],
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Предмет не найден в выбранном слоте.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)



@login_required
@require_POST
def socket_insert_gem(request):
    """
    Вставить камень/кристалл/руну в сокет предмета.

    JSON:
    {
        "target_inventory_item_id": 10,
        "gem_inventory_item_id": 25,
        "socket_position": 1  // опционально; если не передать, сервер выберет первый подходящий пустой сокет
    }
    """
    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        target_id = data.get("target_inventory_item_id") or data.get("targetInventoryItemId")
        gem_id = data.get("gem_inventory_item_id") or data.get("gemInventoryItemId")
        socket_position = data.get("socket_position") or data.get("socketPosition")

        if not target_id:
            raise ValidationError({"target_inventory_item_id": "Передай предмет, куда вставлять камень."})
        if not gem_id:
            raise ValidationError({"gem_inventory_item_id": "Передай камень из инвентаря."})

        target, socket = insert_gem_into_socket(
            character,
            int(target_id),
            int(gem_id),
            int(socket_position) if socket_position not in (None, "") else None,
        )

        return JsonResponse(
            {
                "ok": True,
                "message": "Камень вставлен в сокет.",
                "target_inventory_item_id": target.id,
                "socket_position": socket.position,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )
    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {"ok": False, "error": "Предмет или камень не найден."},
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "Некорректные числовые значения."},
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )


@login_required
@require_POST
def socket_extract_gem(request):
    """
    Извлечь камень из сокета.

    JSON:
    {
        "target_inventory_item_id": 10,
        "socket_position": 1,
        "destroy_gem": false
    }
    """
    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        target_id = data.get("target_inventory_item_id") or data.get("targetInventoryItemId")
        socket_position = data.get("socket_position") or data.get("socketPosition")
        destroy_gem = bool(data.get("destroy_gem") or data.get("destroyGem"))

        if not target_id:
            raise ValidationError({"target_inventory_item_id": "Передай предмет."})
        if not socket_position:
            raise ValidationError({"socket_position": "Передай позицию сокета."})

        target, socket, gem = extract_gem_from_socket(
            character,
            int(target_id),
            int(socket_position),
            destroy_gem=destroy_gem,
        )

        return JsonResponse(
            {
                "ok": True,
                "message": "Камень извлечён." if not destroy_gem else "Камень разрушен.",
                "target_inventory_item_id": target.id,
                "gem_inventory_item_id": gem.id,
                "socket_position": socket.position,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )
    except (RpgInventoryItem.DoesNotExist, RpgInventoryItemSocket.DoesNotExist):
        return JsonResponse(
            {"ok": False, "error": "Предмет или сокет не найден."},
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "Некорректные числовые значения."},
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )
    except Exception as error:
        logger.exception("socket_extract_gem unexpected error")
        return JsonResponse(
            {
                "ok": False,
                "error": f"Ошибка извлечения сокета: {error.__class__.__name__}: {error}",
                "error_type": error.__class__.__name__,
            },
            status=500,
            json_dumps_params={"ensure_ascii": False},
        )


@login_required
@require_POST
def socket_unlock(request):
    """
    Открыть закрытый сокет предмета.

    JSON:
    {
        "target_inventory_item_id": 10,
        "socket_position": 2
    }
    """
    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        target_id = data.get("target_inventory_item_id") or data.get("targetInventoryItemId")
        socket_position = data.get("socket_position") or data.get("socketPosition")

        if not target_id:
            raise ValidationError({"target_inventory_item_id": "Передай предмет."})
        if not socket_position:
            raise ValidationError({"socket_position": "Передай позицию сокета."})

        target, socket = unlock_socket(character, int(target_id), int(socket_position))

        return JsonResponse(
            {
                "ok": True,
                "message": "Сокет открыт.",
                "target_inventory_item_id": target.id,
                "socket_position": socket.position,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )
    except (RpgInventoryItem.DoesNotExist, RpgInventoryItemSocket.DoesNotExist):
        return JsonResponse(
            {"ok": False, "error": "Предмет или сокет не найден."},
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)
    except (TypeError, ValueError):
        return JsonResponse(
            {"ok": False, "error": "Некорректные числовые значения."},
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )

@login_required
@require_POST
def dev_add_item(request):
    """
    Тестовая выдача предмета из Django ItemTemplate.

    JSON:
    {
        "itemId": "small_potion",
        "quantity": 5
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        item_code = data.get("itemId") or data.get("item_code") or data.get("code")
        quantity = int(data.get("quantity", 1))

        if not item_code:
            raise ValidationError({"itemId": "Передай код предмета."})

        item = RpgItemTemplate.objects.prefetch_related("allowed_slots").get(
            code=item_code,
            is_active=True,
        )

        with transaction.atomic():
            result = _grant_item_to_character(character, item, quantity)

        return JsonResponse(
            {
                "ok": True,
                "inventory": None,
                "added": result["added"],
                "notAdded": result["not_added"],
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgItemTemplate.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Шаблон предмета с таким code не найден в Django Admin.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {
                "ok": False,
                "error": "Количество должно быть числом.",
            },
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_POST
def drop_item(request):
    """
    Выбросить предмет из инвентаря на карту.

    JSON:
    {
        "slotIndex": 0,
        "quantity": 1,
        "x": 120,
        "y": 340,
        "mapId": "start_map"
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        slot_index = _validate_slot_index(data.get("slotIndex"))
        quantity = int(data.get("quantity", 1))
        x = _parse_float(data.get("x"), "x", 0)
        y = _parse_float(data.get("y"), "y", 0)
        map_id = _get_request_map_id(data)

        inventory_item = _get_inventory_item_by_slot(character, slot_index)

        if inventory_item.status == RpgInventoryItemStatus.EQUIPPED:
            raise ValidationError("Сначала сними предмет, потом выбрасывай.")

        if quantity <= 0:
            raise ValidationError({"quantity": "Количество должно быть больше 0."})

        if quantity > inventory_item.quantity:
            raise ValidationError({"quantity": "Нельзя выбросить больше, чем есть в стаке."})

        item = inventory_item.item

        with transaction.atomic():
            _decrease_or_delete_inventory_item(inventory_item, quantity)

            world_drop = RpgWorldDrop.objects.create(
                map_id=map_id,
                item=item,
                quantity=quantity,
                x=x,
                y=y,
                dropped_by_character=character,
                payload_json={
                    "source": "inventory_drop",
                    "source_inventory_item_id": inventory_item.id,
                },
            )

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=inventory_item,
                item=item,
                transaction_type=RpgInventoryTransactionType.DELETE,
                quantity=-quantity,
                description=f"Предмет выброшен на карту {map_id}",
                payload_json={
                    "world_drop_id": world_drop.id,
                    "x": x,
                    "y": y,
                    "map_id": map_id,
                },
            )

        return JsonResponse(
            {
                "ok": True,
                "drop": _serialize_world_drop(world_drop),
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Предмет не найден в выбранном слоте.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {
                "ok": False,
                "error": "Количество должно быть числом.",
            },
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)



@login_required
@require_POST
def delete_item(request):
    """
    Удалить предмет из инвентаря без создания world drop.

    JSON:
    {
        "slotIndex": 0,
        "quantity": 1  // опционально; если не передать — удалится весь стак
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        slot_index = _validate_slot_index(data.get("slotIndex"))

        inventory_item = _get_inventory_item_by_slot(character, slot_index)

        is_equipped = (
            inventory_item.status == RpgInventoryItemStatus.EQUIPPED
            or RpgEquippedItem.objects.filter(
                character=character,
                inventory_item=inventory_item,
            ).exists()
        )

        if is_equipped:
            raise ValidationError("Сначала сними предмет, потом удаляй.")

        quantity = int(data.get("quantity", inventory_item.quantity))

        if quantity <= 0:
            raise ValidationError({"quantity": "Количество должно быть больше 0."})

        if quantity > inventory_item.quantity:
            raise ValidationError({"quantity": "Нельзя удалить больше, чем есть в стаке."})

        item = inventory_item.item

        with transaction.atomic():
            _decrease_or_delete_inventory_item(inventory_item, quantity)

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=inventory_item,
                item=item,
                transaction_type=RpgInventoryTransactionType.DELETE,
                quantity=-quantity,
                description="Предмет удалён из инвентаря",
                payload_json={
                    "source": "inventory_delete_slot",
                    "slot_index": slot_index,
                },
            )

        return JsonResponse(
            {
                "ok": True,
                "deletedItemId": item.code,
                "deletedQuantity": quantity,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgInventoryItem.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Предмет не найден в выбранном слоте.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {
                "ok": False,
                "error": "Количество должно быть числом.",
            },
            status=400,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)


@login_required
@require_GET
def list_world_drops(request):
    """
    Получить список предметов, лежащих на карте.

    GET:
    /api/world-drops/list/?mapId=start_map
    """

    map_id = _get_request_map_id(request=request)

    drops = [
        _serialize_world_drop(world_drop)
        for world_drop in _active_world_drops_queryset(map_id)
    ]

    return JsonResponse(
        {
            "ok": True,
            "drops": drops,
        },
        json_dumps_params={"ensure_ascii": False},
    )


@login_required
@require_POST
def pickup_world_drop(request):
    """
    Поднять предмет с карты в инвентарь.

    JSON:
    {
        "dropId": "1",
        "x": 120,
        "y": 340,
        "mapId": "start_map"
    }
    """

    character, _created = _get_or_create_active_character(request.user)

    try:
        data = _json_body(request)
        drop_id = data.get("dropId") or data.get("drop_id")

        if not drop_id:
            raise ValidationError({"dropId": "Передай dropId."})

        map_id = _get_request_map_id(data)
        player_x = _parse_float(data.get("x"), "x", None)
        player_y = _parse_float(data.get("y"), "y", None)

        with transaction.atomic():
            world_drop = (
                RpgWorldDrop.objects
                .select_for_update()
                .select_related("item")
                .prefetch_related("item__allowed_slots")
                .get(id=drop_id, map_id=map_id, is_picked=False)
            )

            if _drop_is_expired(world_drop):
                world_drop.is_picked = True
                world_drop.picked_at = timezone.now()
                world_drop.payload_json = {
                    **(world_drop.payload_json or {}),
                    "expired": True,
                }
                world_drop.save(update_fields=["is_picked", "picked_at", "payload_json", "updated_at"])
                raise ValidationError("Этот предмет уже исчез.")

            if player_x is not None and player_y is not None:
                dx = world_drop.x - player_x
                dy = world_drop.y - player_y
                if dx * dx + dy * dy > DROP_PICKUP_RADIUS * DROP_PICKUP_RADIUS:
                    raise ValidationError("Ты слишком далеко от предмета.")

            allowed, reason = can_character_pick_world_drop(character, world_drop)
            if not allowed:
                raise ValidationError(reason)

            result = _grant_item_to_character(
                character,
                world_drop.item,
                world_drop.quantity,
                transaction_type=RpgInventoryTransactionType.LOOT,
                description="Поднято с земли",
            )

            if result["not_added"] > 0:
                raise ValidationError("В инвентаре нет свободного места.")

            world_drop.is_picked = True
            world_drop.picked_by_character = character
            world_drop.picked_at = timezone.now()
            world_drop.save(update_fields=["is_picked", "picked_by_character", "picked_at", "updated_at"])

            RpgInventoryTransaction.objects.create(
                character=character,
                inventory_item=None,
                item=world_drop.item,
                transaction_type=RpgInventoryTransactionType.LOOT,
                quantity=world_drop.quantity,
                description=f"Поднят предмет с карты {map_id}",
                payload_json={
                    "world_drop_id": world_drop.id,
                    "x": world_drop.x,
                    "y": world_drop.y,
                    "map_id": map_id,
                },
            )

            try:
                from .quest_services import progress_event
                quest_progress_result = progress_event(
                    character=character,
                    event_type="collect_item",
                    target_code=world_drop.item.code,
                    amount=world_drop.quantity,
                    payload={"world_drop_id": world_drop.id, "map_id": map_id},
                )
            except Exception:
                quest_progress_result = {"ok": False, "error": "quest_progress_failed"}

        return JsonResponse(
            {
                "ok": True,
                "dropId": str(world_drop.id),
                "pickedItemId": world_drop.item.code,
                "character": _serialize_character(character),
                "drops": [
                    _serialize_world_drop(drop)
                    for drop in _active_world_drops_queryset(map_id)
                ],
                "quest_progress": quest_progress_result,
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgWorldDrop.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Дроп не найден или уже поднят.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)

@login_required
@require_GET
def character_appearances(request):
    appearances = (
        RpgCharacterAppearance.objects
        .filter(is_active=True)
        .order_by("sort_order", "id")
    )

    return JsonResponse(
        {
            "ok": True,
            "appearances": [
                _serialize_appearance(appearance)
                for appearance in appearances
            ],
        },
        json_dumps_params={"ensure_ascii": False},
    )

@login_required
@require_POST
def select_character_appearance(request):
    try:
        data = _json_body(request)

        appearance_code = (
            data.get("appearanceCode")
            or data.get("appearance_code")
            or data.get("code")
            or ""
        )

        appearance_code = str(appearance_code).strip()

        if not appearance_code:
            raise ValidationError({"appearanceCode": "Передай код внешности."})

        appearance = RpgCharacterAppearance.objects.get(
            code=appearance_code,
            is_active=True,
        )

        character, _created = _get_or_create_active_character(request.user)

        character.appearance = appearance
        character.save(update_fields=["appearance", "updated_at"])

        # Перечитываем с select_related, чтобы сериализация не делала лишний запрос.
        character = (
            RpgCharacter.objects
            .select_related("appearance")
            .get(id=character.id)
        )

        return JsonResponse(
            {
                "ok": True,
                "character": _serialize_character(character),
            },
            json_dumps_params={"ensure_ascii": False},
        )

    except RpgCharacterAppearance.DoesNotExist:
        return JsonResponse(
            {
                "ok": False,
                "error": "Внешность не найдена или отключена.",
            },
            status=404,
            json_dumps_params={"ensure_ascii": False},
        )
    except ValidationError as error:
        return _validation_error_response(error)
