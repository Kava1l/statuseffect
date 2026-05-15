import json

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.sites import AlreadyRegistered
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.html import format_html

from .trade_models import RpgPlayerTrade, RpgPlayerTradeItem
from .world_events.admin import register_world_event_admin
from .party_admin import register_party_admin
from .world_events.models import RpgWorldEventTemplate
from .rift_admin import register_rift_admin
from .knowledge.admin import register_knowledge_admin

from .models import (
    RpgCharacter,
    RpgCharacterAppearance,
    RpgCharacterProfession,
    RpgEquippedItem,
    RpgInventoryItem,
    RpgInventoryTransaction,
    RpgItemAllowedSlot,
    RpgItemSocketTemplate,
    RpgInventoryItemSocket,
    RpgSocketGemBonus,
    RpgSocketGemTemplate,
    RpgSocketSetBonus,
    RpgItemSkillModifier,
    RpgItemStatusEffect,
    RpgItemTemplate,
    RpgSkill,
    RpgSkillStatusEffect,
    RpgProfession,
    RpgCharacterStatusEffect,
    RpgStatusEffectTemplate,
    RpgWeaponSkillSlot,
    RpgResourceTemplate,
    RpgResourceDrop,
    RpgResourceSpawnPoint,
    RpgResourceWorldInstance,
    RpgGatherResultLog,
)

from .crafting_models import (
    RpgCraftingIngredient,
    RpgCraftingRecipe,
    RpgCraftingResultLog,
    RpgCraftingStationSpawnPoint,
    RpgCraftingStationType,
)

try:
    from .models import RpgWorldDrop
except ImportError:
    RpgWorldDrop = None

from .combat_models import (
    RpgMobLootDrop,
    RpgMobSkillSlot,
    RpgMobSpawnPoint,
    RpgMobStatusEffect,
    RpgMobTemplate,
    RpgMobWorldInstance,
    RpgPveBattleResultLog,
)

from .npc_models import (
    RpgDialogue,
    RpgDialogueChoice,
    RpgDialogueNode,
    RpgNpcDialogueLink,
    RpgNpcFaction,
    RpgNpcShop,
    RpgNpcShopItem,
    RpgNpcSpawnPoint,
    RpgNpcTemplate,
    RpgPlayerFlag,
)


from .pvp_models import (
    RpgPvpKillLog,
    RpgPvpProfile,
    RpgPvpZoneRule,
)

from .quest_models import (
    RpgCharacterQuest,
    RpgCharacterQuestObjective,
    RpgQuest,
    RpgQuestObjective,
)

try:
    from accounts.core.admin_site import portal_admin_site, moderator_admin_site, safe_register
except ImportError:
    portal_admin_site = admin.site
    moderator_admin_site = None

    def safe_register(site, model, admin_class):
        try:
            site.register(model, admin_class)
        except AlreadyRegistered:
            pass


class RpgItemAllowedSlotInline(admin.TabularInline):
    model = RpgItemAllowedSlot
    extra = 1


class RpgItemSocketTemplateInline(admin.TabularInline):
    model = RpgItemSocketTemplate
    extra = 1
    fields = (
        "position",
        "socket_color",
        "socket_level",
        "is_unlocked_by_default",
        "required_character_level",
        "unlock_item_code",
        "unlock_cost_gold",
        "payload_json",
    )


class RpgSocketGemBonusInline(admin.TabularInline):
    model = RpgSocketGemBonus
    extra = 1
    fields = ("stat_key", "value", "value_type", "per_upgrade_value", "is_active", "sort_order")


class RpgWeaponSkillSlotInline(admin.TabularInline):
    model = RpgWeaponSkillSlot
    extra = 3
    max_num = 3


class RpgSkillStatusEffectInline(admin.TabularInline):
    model = RpgSkillStatusEffect
    extra = 1
    autocomplete_fields = ("effect",)
    fields = ("effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")


class RpgItemStatusEffectInline(admin.TabularInline):
    model = RpgItemStatusEffect
    extra = 1
    autocomplete_fields = ("effect",)
    fields = ("trigger", "effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")


class RpgItemSkillModifierInline(admin.TabularInline):
    model = RpgItemSkillModifier
    extra = 1
    autocomplete_fields = ("skill", "added_status_effect")
    fields = (
        "skill",
        "power_delta",
        "power_multiplier",
        "cooldown_seconds_delta",
        "cooldown_multiplier",
        "resource_cost_delta",
        "resource_cost_multiplier",
        "range_pixels_delta",
        "range_multiplier",
        "effect_json_merge",
        "added_status_effect",
        "proc_chance_percent",
        "duration_seconds",
        "is_active",
        "sort_order",
    )




class RpgItemTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "code", "title", "item_type", "weapon_type", "armor_weight", "rarity",
        "required_level", "is_equippable", "is_usable", "is_stackable", "is_active",
    )
    list_filter = (
        "item_type", "weapon_type", "armor_weight", "rarity",
        "is_equippable", "is_usable", "is_stackable", "is_active",
    )
    search_fields = ("code", "title", "description")
    inlines = [RpgItemAllowedSlotInline, RpgItemSocketTemplateInline, RpgWeaponSkillSlotInline, RpgItemStatusEffectInline, RpgItemSkillModifierInline]
    fieldsets = (
        ("Основное", {"fields": (
            "code", "title", "description", "item_type", "weapon_type", "armor_weight",
            "rarity", "is_equippable", "is_usable", "is_stackable", "max_stack", "is_active",
        )}),
        ("ЛКМ / обычная атака оружия", {"fields": (
            "is_two_handed",
            "attack_shape",
            "attack_range_pixels",
            "attack_arc_degrees",
            "attack_radius_pixels",
            "basic_attack_power",
            "basic_attack_damage_type",
            "basic_attack_scaling_stat",
            "basic_attack_scaling_multiplier",
            "basic_attack_cooldown_seconds",
            "projectile_speed_pixels",
            "projectile_size_pixels",
            "weapon_animation_key",
        )}),
        ("Базовые параметры", {"fields": ("base_damage_min", "base_damage_max", "base_armor", "price_gold")}),
        ("Требования", {"fields": (
            "required_level", "required_strength", "required_agility", "required_intelligence",
            "required_vitality", "required_wisdom", "required_luck",
        )}),
        ("Бонусы к статам", {"fields": (
            "bonus_strength", "bonus_agility", "bonus_intelligence", "bonus_vitality", "bonus_wisdom", "bonus_luck",
        )}),
        ("Боевые бонусы", {"fields": (
            "bonus_max_hp", "bonus_max_mana", "bonus_max_stamina", "bonus_attack_power", "bonus_magic_power",
            "bonus_defense", "bonus_resistance", "bonus_speed", "bonus_crit_chance", "bonus_dodge_chance",
        )}),
        ("Визуал / payload", {"fields": ("icon", "sprite_key", "payload_json")}),
    )


class RpgPlayerTradeItemInline(admin.TabularInline):
    model = RpgPlayerTradeItem
    extra = 0
    readonly_fields = ("owner", "inventory_item", "quantity", "created_at")
    fields = ("owner", "inventory_item", "quantity", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class RpgPlayerTradeAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "requester",
        "target",
        "status",
        "requester_currency_amount",
        "target_currency_amount",
        "requester_ready",
        "target_ready",
        "requester_confirmed",
        "target_confirmed",
        "created_at",
        "expires_at",
        "completed_at",
    )
    list_filter = ("status", "created_at", "completed_at")
    search_fields = ("requester__name", "target__name")
    readonly_fields = (
        "requester",
        "target",
        "status",
        "requester_ready",
        "target_ready",
        "requester_confirmed",
        "target_confirmed",
        "requester_currency_amount",
        "target_currency_amount",
        "cancel_reason",
        "error_text",
        "payload_json",
        "expires_at",
        "completed_at",
        "created_at",
        "updated_at",
    )
    inlines = [RpgPlayerTradeItemInline]

    def has_add_permission(self, request):
        return False


class RpgPlayerTradeItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "trade",
        "owner",
        "inventory_item",
        "quantity",
        "created_at",
    )
    list_filter = ("created_at",)
    search_fields = (
        "owner__name",
        "inventory_item__item__code",
        "inventory_item__item__title",
    )
    readonly_fields = (
        "trade",
        "owner",
        "inventory_item",
        "quantity",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class RpgSkillAdmin(admin.ModelAdmin):
    list_display = (
        "code", "title", "damage_type", "target_type", "scaling_stat", "power",
        "resource_type", "resource_cost", "cooldown_seconds", "range_pixels", "is_active",
    )
    list_filter = ("damage_type", "target_type", "scaling_stat", "resource_type", "is_active")
    search_fields = ("code", "title", "description")
    inlines = [RpgSkillStatusEffectInline]


class RpgStatusEffectTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "title",
        "effect_type",
        "target_type",
        "max_level",
        "max_stacks",
        "base_duration_seconds",
        "extend_duration_chance_percent",
        "level_up_chance_percent",
        "granted_skill",
        "is_default",
        "is_active",
    )
    list_filter = ("effect_type", "target_type", "is_default", "is_active")
    search_fields = ("code", "title", "description")
    ordering = ("effect_type", "sort_order", "code")
    fieldsets = (
        ("Основное", {"fields": ("code", "title", "description", "effect_type", "target_type", "icon", "is_default", "is_active", "sort_order")}),
        ("Уровни и длительность", {"fields": (
            "max_level",
            "max_stacks",
            "base_duration_seconds",
            "duration_per_level_seconds",
            "extend_duration_chance_percent",
            "level_up_chance_percent",
            "tick_interval_seconds",
        )}),
        ("Статы и боевой эффект", {"fields": ("stat_modifiers_json", "effect_payload_json")}),
        ("Выдачи", {
            "fields": ("grants_json",),
            "description": "items/events/mobs. Например: {'items': [{'code': 'small_potion', 'quantity': 1}], 'events': [{'event_type': 'buff_trigger', 'target_code': 'blessing'}], 'mobs': [{'code': 'training_dummy', 'count': 1}]}",
        }),
        ("Навык на панель", {"fields": ("granted_skill", "skill_slot_number")}),
        ("Визуал / партиклы", {"fields": ("visual_json",)}),
    )


class RpgCharacterStatusEffectInline(admin.TabularInline):
    model = RpgCharacterStatusEffect
    extra = 0
    fields = ("template", "level", "stack_count", "source", "expires_at")
    readonly_fields = ("started_at", "updated_at")


class RpgCharacterStatusEffectAdmin(admin.ModelAdmin):
    list_display = ("character", "template", "level", "stack_count", "source", "expires_at", "updated_at")
    list_filter = ("template__effect_type", "template", "source", "expires_at")
    search_fields = ("character__name", "character__user__username", "template__code", "template__title")
    readonly_fields = ("started_at", "updated_at")


class RpgItemAllowedSlotAdmin(admin.ModelAdmin):
    list_display = ("item", "slot_code")
    list_filter = ("slot_code", "item__item_type")
    search_fields = ("item__code", "item__title", "slot_code")


class RpgItemStatusEffectAdmin(admin.ModelAdmin):
    list_display = ("item", "trigger", "effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")
    list_filter = ("trigger", "is_active", "effect__effect_type")
    search_fields = ("item__code", "item__title", "effect__code", "effect__title")
    autocomplete_fields = ("item", "effect")


class RpgSkillStatusEffectAdmin(admin.ModelAdmin):
    list_display = ("skill", "effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")
    list_filter = ("is_active", "effect__effect_type")
    search_fields = ("skill__code", "skill__title", "effect__code", "effect__title")
    autocomplete_fields = ("skill", "effect")


class RpgItemSkillModifierAdmin(admin.ModelAdmin):
    list_display = ("item", "skill", "power_delta", "power_multiplier", "cooldown_seconds_delta", "cooldown_multiplier", "added_status_effect", "proc_chance_percent", "is_active", "sort_order")
    list_filter = ("is_active", "skill__damage_type", "added_status_effect__effect_type")
    search_fields = ("item__code", "item__title", "skill__code", "skill__title", "added_status_effect__code", "added_status_effect__title")
    autocomplete_fields = ("item", "skill", "added_status_effect")


class RpgWeaponSkillSlotAdmin(admin.ModelAdmin):
    list_display = ("weapon", "slot_number", "skill")
    list_filter = ("slot_number", "weapon__weapon_type")
    search_fields = ("weapon__code", "weapon__title", "skill__code", "skill__title")


class RpgInventoryItemInline(admin.TabularInline):
    model = RpgInventoryItem
    extra = 0
    fields = ("item", "quantity", "slot_index", "status", "durability_current", "durability_max", "bound_to_character")


class RpgEquippedItemInline(admin.TabularInline):
    model = RpgEquippedItem
    extra = 0
    fields = ("slot_code", "inventory_item")


class RpgCharacterProfessionInline(admin.TabularInline):
    model = RpgCharacterProfession
    extra = 0
    fields = (
        "profession",
        "level",
        "total_xp",
        "free_points",
        "stat_luck",
        "stat_gather_speed",
        "stat_double_loot",
    )
    readonly_fields = ()




class RpgPvpProfileAdmin(admin.ModelAdmin):
    list_display = (
        "character",
        "pvp_enabled",
        "criminal_score",
        "criminal_profession",
        "innocent_kills",
        "pvp_kills",
        "deaths",
        "bounty_gold",
        "outlaw_until",
    )
    list_filter = ("pvp_enabled", "criminal_profession", "outlaw_until")
    search_fields = ("character__name", "character__user__username")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Флаг PvP", {"fields": ("character", "pvp_enabled", "disable_pending_until", "combat_lock_until")}),
        ("Статистика", {"fields": ("pvp_kills", "innocent_kills", "deaths")}),
        ("Преступность", {"fields": ("criminal_score", "criminal_profession", "bounty_gold", "outlaw_until", "last_crime_at")}),
        ("Payload", {"fields": ("payload_json",), "classes": ("collapse",)}),
        ("Служебное", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )


class RpgPvpZoneRuleAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "title",
        "map_id",
        "zone_type",
        "green_policy",
        "shape",
        "priority",
        "is_active",
    )
    list_filter = ("map_id", "zone_type", "green_policy", "shape", "is_active")
    search_fields = ("code", "title", "map_id")
    fieldsets = (
        ("Основное", {"fields": ("code", "title", "map_id", "zone_type", "green_policy", "priority", "is_active")}),
        ("Форма", {"fields": ("shape", "x", "y", "radius_pixels", "x1", "y1", "x2", "y2")}),
        ("Payload", {"fields": ("payload_json",), "classes": ("collapse",)}),
    )


class RpgPvpKillLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "killer",
        "victim",
        "map_id",
        "zone_type",
        "is_crime",
        "crime_points",
        "killer_criminal_profession",
        "created_at",
    )
    list_filter = ("is_crime", "zone_type", "killer_criminal_profession", "map_id", "created_at")
    search_fields = ("killer__name", "victim__name", "killer__user__username", "victim__user__username")
    readonly_fields = (
        "killer",
        "victim",
        "map_id",
        "x",
        "y",
        "zone_type",
        "is_crime",
        "crime_points",
        "killer_pvp_enabled",
        "victim_pvp_enabled",
        "killer_criminal_profession",
        "payload_json",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

class RpgCharacterAppearanceAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "title",
        "atlas_key",
        "default_frame",
        "is_default",
        "is_active",
        "sort_order",
    )
    list_filter = ("is_active", "is_default")
    search_fields = ("code", "title", "atlas_key")
    ordering = ("sort_order", "id")
    fieldsets = (
        ("Основное", {
            "fields": (
                "code",
                "title",
                "preview_image",
                "is_default",
                "is_active",
                "sort_order",
            )
        }),
        ("Phaser atlas", {
            "fields": (
                "atlas_key",
                "atlas_json",
                "atlas_base_path",
                "default_frame",
                "animations_json",
                "width",
                "height",
            )
        }),
    )

class RpgCharacterAdmin(admin.ModelAdmin):
    list_display = (
        "name", "user", "appearance", "level", "total_xp", "current_hp",
        "current_mana", "current_stamina", "is_active", "created_at",
    )
    list_filter = ("is_active", "level")
    search_fields = ("name", "user__username", "nakama_user_id")
    inlines = [
        RpgEquippedItemInline,
        RpgCharacterProfessionInline,
        RpgCharacterStatusEffectInline,
    ]
    fieldsets = (
        ("Основное", {"fields": ("user", "name", "appearance", "is_active", "nakama_user_id")}),
        ("Прогресс", {"fields": ("level", "total_xp", "free_stat_points")}),
        ("Базовые статы", {"fields": (
            "base_strength", "base_agility", "base_intelligence", "base_vitality", "base_wisdom", "base_luck",
        )}),
        ("Текущие ресурсы", {"fields": ("current_hp", "current_mana", "current_stamina")}),
    )


class RpgCharacterProfessionAdmin(admin.ModelAdmin):
    list_display = (
        "character",
        "profession",
        "level",
        "total_xp",
        "free_points",
        "stat_luck",
        "stat_gather_speed",
        "stat_double_loot",
    )
    list_filter = ("profession", "level")
    search_fields = ("character__name", "profession__code", "profession__title")
    ordering = ("character", "profession")


class RpgResourceDropAdmin(admin.ModelAdmin):
    list_display = (
        "resource",
        "item",
        "quality",
        "chance_percent",
        "quantity_min",
        "quantity_max",
        "required_profession_level",
        "is_active",
        "sort_order",
    )
    list_filter = ("quality", "is_active", "resource")
    search_fields = ("resource__code", "resource__title", "item__code", "item__title")
    ordering = ("resource", "sort_order", "id")


class RpgSocketGemTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "item", "gem_type", "socket_color", "required_socket_level",
        "required_character_level", "max_upgrade_level", "is_unique",
        "conflict_group", "set_code", "is_active",
    )
    list_filter = ("gem_type", "socket_color", "is_unique", "is_active", "set_code")
    search_fields = ("item__code", "item__title", "conflict_group", "set_code")
    autocomplete_fields = ("item",)
    inlines = [RpgSocketGemBonusInline]
    fieldsets = (
        ("Основное", {"fields": (
            "item", "gem_type", "socket_color", "allowed_socket_colors", "is_active",
        )}),
        ("Требования", {"fields": (
            "required_socket_level", "required_character_level", "allowed_item_types", "allowed_weapon_types",
        )}),
        ("Баланс", {"fields": ("max_upgrade_level", "is_unique", "conflict_group", "set_code")}),
        ("Payload", {"fields": ("payload_json",), "classes": ("collapse",)}),
    )


class RpgSocketGemBonusAdmin(admin.ModelAdmin):
    list_display = ("gem", "stat_key", "value", "value_type", "per_upgrade_value", "is_active", "sort_order")
    list_filter = ("stat_key", "value_type", "is_active")
    search_fields = ("gem__item__code", "gem__item__title", "stat_key")
    autocomplete_fields = ("gem",)


class RpgSocketSetBonusAdmin(admin.ModelAdmin):
    list_display = ("set_code", "title", "required_count", "stat_key", "value", "value_type", "is_active", "sort_order")
    list_filter = ("set_code", "required_count", "stat_key", "value_type", "is_active")
    search_fields = ("set_code", "title", "stat_key")


class RpgItemSocketTemplateAdmin(admin.ModelAdmin):
    list_display = ("item", "position", "socket_color", "socket_level", "is_unlocked_by_default", "required_character_level")
    list_filter = ("socket_color", "socket_level", "is_unlocked_by_default")
    search_fields = ("item__code", "item__title")
    autocomplete_fields = ("item",)


class RpgInventoryItemSocketAdmin(admin.ModelAdmin):
    list_display = ("inventory_item", "position", "socket_color", "socket_level", "is_unlocked", "inserted_gem_inventory_item")
    list_filter = ("socket_color", "socket_level", "is_unlocked")
    search_fields = (
        "inventory_item__character__name",
        "inventory_item__item__code",
        "inventory_item__item__title",
        "inserted_gem_inventory_item__item__code",
        "inserted_gem_inventory_item__item__title",
    )
    autocomplete_fields = ("inventory_item", "template", "inserted_gem_inventory_item")


class RpgInventoryItemAdmin(admin.ModelAdmin):
    list_display = (
        "character", "item", "quantity", "slot_index", "status", "durability_current",
        "durability_max", "bound_to_character", "acquired_at",
    )
    list_filter = ("status", "bound_to_character", "item__item_type", "item__rarity")
    search_fields = ("character__name", "item__code", "item__title")
    ordering = ("character", "slot_index", "-acquired_at")


class RpgEquippedItemAdmin(admin.ModelAdmin):
    list_display = ("character", "slot_code", "inventory_item", "equipped_at")
    list_filter = ("slot_code",)
    search_fields = ("character__name", "inventory_item__item__code", "inventory_item__item__title")


class RpgInventoryTransactionAdmin(admin.ModelAdmin):
    list_display = ("character", "transaction_type", "item", "quantity", "description", "created_at")
    list_filter = ("transaction_type", "created_at")
    search_fields = ("character__name", "item__code", "item__title", "description")
    readonly_fields = ("created_at",)


if RpgWorldDrop is not None:
    class RpgWorldDropAdmin(admin.ModelAdmin):
        list_display = (
            "id", "map_id", "item", "quantity", "x", "y", "dropped_by_character",
            "picked_by_character", "is_picked", "created_at", "picked_at",
        )
        list_filter = ("map_id", "is_picked", "item__item_type", "item__rarity", "created_at")
        search_fields = ("item__code", "item__title", "dropped_by_character__name", "picked_by_character__name")
        readonly_fields = ("created_at", "updated_at")
        ordering = ("-created_at", "-id")


class RpgMobSkillSlotInline(admin.TabularInline):
    model = RpgMobSkillSlot
    extra = 1
    max_num = 6


class RpgMobStatusEffectInline(admin.TabularInline):
    model = RpgMobStatusEffect
    extra = 1
    autocomplete_fields = ("effect",)
    fields = ("trigger", "effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")


class RpgMobLootDropInline(admin.TabularInline):
    model = RpgMobLootDrop
    extra = 1



SPAWN_TIME_TAG_CHOICES = (
    ("Day", "День / Day"),
    ("Night", "Ночь / Night"),
    ("Dawn", "Рассвет / Dawn"),
    ("Dusk", "Закат / Dusk"),
    ("Midnight", "Глубокая ночь / Midnight"),
    ("SunActive", "Солнце активно / SunActive"),
    ("MoonActive", "Луна активна / MoonActive"),
    ("LowLight", "Сумерки / LowLight"),
    ("Darkness", "Темнота / Darkness"),

    ("DoubleXP", "Событие: x2 опыт / DoubleXP"),
    ("BloodMoon", "Событие: кровавая луна / BloodMoon"),
    ("EventBloodMoon", "Событие: кровавая луна / EventBloodMoon"),
    ("Meteor", "Событие: метеорит / Meteor"),
    ("EventMeteor", "Событие: метеорит / EventMeteor"),
    ("EmpoweredMobs", "Событие: усиленные мобы / EmpoweredMobs"),
    ("NightmareMobs", "Событие: кошмарные мобы / NightmareMobs"),
)

SPAWN_DAY_PHASE_CHOICES = (
    ("dawn", "Рассвет"),
    ("morning", "Утро"),
    ("day", "День"),
    ("evening", "Вечер"),
    ("dusk", "Закат"),
    ("night", "Ночь"),
    ("midnight", "Глубокая ночь"),
)

SPAWN_MOON_PHASE_CHOICES = (
    ("new_moon", "Новолуние"),
    ("waxing_crescent", "Растущий серп"),
    ("first_quarter", "Первая четверть"),
    ("waxing_gibbous", "Растущая луна"),
    ("full_moon", "Полнолуние"),
    ("waning_gibbous", "Убывающая луна"),
    ("last_quarter", "Последняя четверть"),
    ("waning_crescent", "Стареющий серп"),
)


def _spawn_conditions_payload(obj):
    payload = getattr(obj, "payload_json", None)
    if not isinstance(payload, dict):
        return {}

    conditions = payload.get("spawn_conditions") or payload.get("time_conditions") or {}
    return conditions if isinstance(conditions, dict) else {}


def _as_admin_list(value):
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(value).strip()]


def _world_event_code_choices():
    try:
        return [
            (event.code, f"{event.title} [{event.code}]")
            for event in RpgWorldEventTemplate.objects.filter(is_active=True).order_by("title", "code")
        ]
    except Exception:
        return []


def _event_effects_payload(obj):
    value = getattr(obj, "effects_json", None)
    return value if isinstance(value, dict) else {}


def _event_conditions_payload(obj):
    effects = _event_effects_payload(obj)
    conditions = (
        effects.get("conditions")
        or effects.get("time_conditions")
        or effects.get("event_conditions")
        or {}
    )
    return conditions if isinstance(conditions, dict) else {}


def _minutes_to_time(value):
    if value is None or value == "":
        return None
    try:
        minute = int(value) % (24 * 60)
    except (TypeError, ValueError):
        return None
    return f"{minute // 60:02d}:{minute % 60:02d}"


def _time_to_minutes(value):
    if not value:
        return None
    return int(value.hour) * 60 + int(value.minute)


def _spawn_conditions_summary(obj):
    conditions = _spawn_conditions_payload(obj)
    parts = []

    required_tags = _as_admin_list(conditions.get("required_tags"))
    if required_tags:
        parts.append("нужны: " + ", ".join(required_tags))

    forbidden_tags = _as_admin_list(conditions.get("forbidden_tags"))
    if forbidden_tags:
        parts.append("запрет: " + ", ".join(forbidden_tags))

    phases = _as_admin_list(conditions.get("phases_any"))
    if phases:
        parts.append("фазы: " + ", ".join(phases))

    moon = _as_admin_list(conditions.get("moon_phases_any"))
    if moon:
        parts.append("луна: " + ", ".join(moon))

    event_codes = _as_admin_list(
        conditions.get("event_codes_any")
        or conditions.get("events_any")
        or conditions.get("required_events")
    )
    if event_codes:
        parts.append("события: " + ", ".join(event_codes))

    min_minute = conditions.get("min_minute")
    max_minute = conditions.get("max_minute")
    if min_minute is not None or max_minute is not None:
        start = _minutes_to_time(min_minute) or "00:00"
        end = _minutes_to_time(max_minute) or "23:59"
        parts.append(f"время: {start}–{end}")

    return "; ".join(parts) if parts else "всегда"


class RpgSpawnConditionsAdminFormMixin(forms.ModelForm):
    """
    Показывает условия спавна отдельными полями в админке.

    Важно: чтобы не делать миграцию и не ломать уже существующую фильтрацию,
    значения сохраняются в payload_json.spawn_conditions автоматически.
    Контент-менеджеру больше не нужно писать JSON руками.
    """

    spawn_required_tags = forms.MultipleChoiceField(
        label="Нужные теги времени",
        choices=SPAWN_TIME_TAG_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Моб/точка будет доступна только если все выбранные теги активны. Пусто = не проверять.",
    )
    spawn_forbidden_tags = forms.MultipleChoiceField(
        label="Запрещённые теги времени",
        choices=SPAWN_TIME_TAG_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Если выбранный тег активен, спавн будет запрещён. Пусто = не проверять.",
    )
    spawn_day_phases = forms.MultipleChoiceField(
        label="Разрешённые фазы суток",
        choices=SPAWN_DAY_PHASE_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Например: night + midnight для ночного моба. Пусто = любая фаза суток.",
    )
    spawn_moon_phases = forms.MultipleChoiceField(
        label="Разрешённые фазы луны",
        choices=SPAWN_MOON_PHASE_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Например: full_moon для оборотня или new_moon для духов. Пусто = любая фаза луны.",
    )
    spawn_event_codes = forms.MultipleChoiceField(
        label="События для спавна",
        choices=(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Моб/точка будет спавниться только если активно хотя бы одно выбранное событие. Пусто = не проверять событие.",
    )
    spawn_time_start = forms.TimeField(
        label="Спавн с",
        required=False,
        input_formats=["%H:%M"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
        help_text="Опционально. Если начало больше конца, диапазон считается через полночь, например 22:00–05:00.",
    )
    spawn_time_end = forms.TimeField(
        label="Спавн до",
        required=False,
        input_formats=["%H:%M"],
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
        help_text="Опционально. Конец диапазона по реальному времени выбранного часового пояса.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        conditions = _spawn_conditions_payload(self.instance)

        self.fields["spawn_required_tags"].initial = _as_admin_list(conditions.get("required_tags"))
        self.fields["spawn_forbidden_tags"].initial = _as_admin_list(conditions.get("forbidden_tags"))
        self.fields["spawn_day_phases"].initial = _as_admin_list(conditions.get("phases_any"))
        self.fields["spawn_moon_phases"].initial = _as_admin_list(conditions.get("moon_phases_any"))
        self.fields["spawn_event_codes"].choices = _world_event_code_choices()
        self.fields["spawn_event_codes"].initial = _as_admin_list(
            conditions.get("event_codes_any")
            or conditions.get("events_any")
            or conditions.get("required_events")
        )
        self.fields["spawn_time_start"].initial = _minutes_to_time(conditions.get("min_minute"))
        self.fields["spawn_time_end"].initial = _minutes_to_time(conditions.get("max_minute"))

    def _apply_spawn_conditions_to_instance(self, instance):
        payload = instance.payload_json if isinstance(instance.payload_json, dict) else {}
        conditions = payload.get("spawn_conditions")
        conditions = conditions.copy() if isinstance(conditions, dict) else {}

        def set_or_remove(key, value):
            if value in (None, "", [], (), set()):
                conditions.pop(key, None)
            else:
                conditions[key] = value

        set_or_remove("required_tags", list(self.cleaned_data.get("spawn_required_tags") or []))
        set_or_remove("forbidden_tags", list(self.cleaned_data.get("spawn_forbidden_tags") or []))
        set_or_remove("phases_any", list(self.cleaned_data.get("spawn_day_phases") or []))
        set_or_remove("moon_phases_any", list(self.cleaned_data.get("spawn_moon_phases") or []))
        set_or_remove("event_codes_any", list(self.cleaned_data.get("spawn_event_codes") or []))
        set_or_remove("min_minute", _time_to_minutes(self.cleaned_data.get("spawn_time_start")))
        set_or_remove("max_minute", _time_to_minutes(self.cleaned_data.get("spawn_time_end")))

        if conditions:
            payload["spawn_conditions"] = conditions
        else:
            payload.pop("spawn_conditions", None)

        instance.payload_json = payload

    def save(self, commit=True):
        instance = super().save(commit=False)
        self._apply_spawn_conditions_to_instance(instance)
        if commit:
            instance.save()
            self.save_m2m()
        return instance

class RpgMobTemplateAdminForm(RpgSpawnConditionsAdminFormMixin, forms.ModelForm):
    class Meta:
        model = RpgMobTemplate
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if "carcass_resource" in self.fields:
            self.fields["carcass_resource"].queryset = (
                RpgResourceTemplate.objects
                .filter(
                    resource_type=RpgResourceTemplate.RESOURCE_TYPE_CARCASS,
                    is_active=True,
                )
                .order_by("title", "code")
            )


class RpgMobTemplateAdmin(admin.ModelAdmin):
    form = RpgMobTemplateAdminForm
    list_display = (
        "code", "title", "rank", "behavior", "base_level", "base_hp", "base_attack_power",
        "base_defense", "xp_reward", "carcass_resource", "carcass_chance_percent",
        "spawn_conditions_display", "is_active",
    )
    list_filter = (
        "rank",
        "behavior",
        "damage_type",
        "is_active",
        "base_level",
        "carcass_resource",
    )
    search_fields = ("code", "title", "subtitle", "description")
    inlines = [RpgMobSkillSlotInline, RpgMobStatusEffectInline, RpgMobLootDropInline]
    fieldsets = (
        ("Основное", {"fields": (
            "code", "title", "subtitle", "description", "rank", "behavior", "damage_type", "is_active",
        )}),
        ("Базовые статы", {"fields": (
            "base_level", "level_scale_percent", "base_hp", "base_mana", "base_stamina",
            "base_attack_power", "base_magic_power", "base_defense", "base_resistance",
            "base_speed", "base_crit_chance", "base_dodge_chance",
        )}),
        ("Автоскейл", {"fields": ("hp_scale_percent", "attack_scale_percent", "defense_scale_percent")}),
        ("Поведение / дистанции", {"fields": (
            "aggro_range_pixels", "leash_range_pixels", "attack_range_pixels", "action_cooldown_seconds",
        )}),
        ("Награды", {"fields": ("xp_reward", "gold_reward_min", "gold_reward_max")}),
        ("Свежевание / туша", {"fields": (
            "carcass_resource",
            "carcass_chance_percent",
            "carcass_offset_radius_pixels",
        ), "description": (
            "Если выбрана туша и шанс больше 0, после смерти моба на месте смерти "
            "появится одноразовый ресурс. Его можно добыть клавишей E, как руду."
        )}),
        ("Условия спавна по времени", {
            "fields": (
                "spawn_required_tags",
                "spawn_forbidden_tags",
                "spawn_day_phases",
                "spawn_moon_phases",
                "spawn_event_codes",
                "spawn_time_start",
                "spawn_time_end",
            ),
            "description": (
                "Эти поля автоматически сохраняются в payload_json.spawn_conditions. "
                "JSON руками писать больше не нужно. Условия шаблона моба применяются ко всем его точкам спавна."
            ),
        }),
        ("Визуал / прочий payload", {
            "fields": ("icon", "sprite_key", "image", "animations_json", "payload_json"),
            "description": (
                "payload_json оставлен для прочих технических данных. "
                "Для lazy-load анимаций можно указать: "
                "{\"atlas\":\"goblin\",\"atlasJson\":\"/static/rpg/assets/mobs/goblin/animGob.json\","
                "\"atlasBasePath\":\"/static/rpg/assets/mobs/goblin/\"}. "
                "Для времени используй поля выше."
            ),
        }),
    )


    def spawn_conditions_display(self, obj):
        return _spawn_conditions_summary(obj)
    spawn_conditions_display.short_description = "Условия спавна"


class RpgMobSkillSlotAdmin(admin.ModelAdmin):
    list_display = ("mob", "slot_number", "skill", "weight", "min_hp_percent", "max_hp_percent", "is_active")
    list_filter = ("is_active", "slot_number", "skill__damage_type")
    search_fields = ("mob__code", "mob__title", "skill__code", "skill__title")


class RpgMobStatusEffectAdmin(admin.ModelAdmin):
    list_display = ("mob", "trigger", "effect", "level", "stack_count", "proc_chance_percent", "duration_seconds", "is_active", "sort_order")
    list_filter = ("trigger", "is_active", "effect__effect_type")
    search_fields = ("mob__code", "mob__title", "effect__code", "effect__title")
    autocomplete_fields = ("mob", "effect")


class RpgMobSpawnPointAdminForm(RpgSpawnConditionsAdminFormMixin, forms.ModelForm):
    class Meta:
        model = RpgMobSpawnPoint
        fields = "__all__"


class RpgMobSpawnPointAdmin(admin.ModelAdmin):
    form = RpgMobSpawnPointAdminForm
    list_display = ("code", "map_id", "mob", "x", "y", "level_override", "max_alive", "respawn_seconds", "spawn_conditions_display", "is_active")
    list_filter = ("map_id", "is_active", "mob__rank")
    search_fields = ("code", "map_id", "mob__code", "mob__title")

    def get_fieldsets(self, request, obj=None):
        model_fields = {field.name for field in self.model._meta.fields}
        base_fields = [
            field_name
            for field_name in (
                "code", "map_id", "mob", "x", "y", "level_override",
                "max_alive", "respawn_seconds", "is_active",
            )
            if field_name in model_fields
        ]
        fieldsets = [("Основное", {"fields": tuple(base_fields)})]

        fieldsets.append((
            "Условия спавна по времени",
            {
                "fields": (
                    "spawn_required_tags",
                    "spawn_forbidden_tags",
                    "spawn_day_phases",
                    "spawn_moon_phases",
                    "spawn_event_codes",
                    "spawn_time_start",
                    "spawn_time_end",
                ),
                "description": (
                    "Эти поля относятся только к конкретной точке спавна. "
                    "Условия точки и условия шаблона моба применяются вместе."
                ),
            },
        ))

        if "payload_json" in model_fields:
            fieldsets.append((
                "Прочий payload",
                {
                    "fields": ("payload_json",),
                    "description": "Для времени используй поля выше; payload_json оставлен для технических данных.",
                },
            ))

        return fieldsets

    def spawn_conditions_display(self, obj):
        return _spawn_conditions_summary(obj)
    spawn_conditions_display.short_description = "Условия спавна"


class RpgMobWorldInstanceAdmin(admin.ModelAdmin):
    list_display = ("instance_key", "map_id", "mob", "status", "level", "current_hp", "max_hp", "nakama_match_id", "spawned_at", "died_at")
    list_filter = ("status", "map_id", "mob__rank")
    search_fields = ("instance_key", "nakama_match_id", "mob__code", "mob__title")
    readonly_fields = ("spawned_at", "updated_at")


class RpgMobLootDropAdmin(admin.ModelAdmin):
    list_display = ("mob", "item", "min_quantity", "max_quantity", "drop_chance_percent", "is_active", "sort_order")
    list_filter = ("is_active", "drop_chance_percent", "item__rarity", "item__item_type")
    search_fields = ("mob__code", "mob__title", "item__code", "item__title")


class RpgPveBattleResultLogAdmin(admin.ModelAdmin):
    list_display = ("id", "character", "mob", "status", "finish_reason", "nakama_match_id", "created_at", "completed_at")
    list_filter = ("status", "finish_reason", "created_at", "mob__rank")
    search_fields = ("character__name", "mob__code", "mob__title", "nakama_match_id")
    readonly_fields = (
        "character", "mob", "spawn_point", "nakama_match_id", "status", "finish_reason",
        "player_snapshot_json", "mob_snapshot_json", "actions_json", "rewards_json", "error_text",
        "started_at", "completed_at", "created_at",
    )


class RpgProfessionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "code",
        "max_level",
        "stat_points_per_level",
        "sort_order",
        "is_active",
    )
    list_filter = ("is_active",)
    search_fields = ("code", "title", "description")
    ordering = ("sort_order", "id")


class RpgResourceDropInline(admin.TabularInline):
    model = RpgResourceDrop
    extra = 1
    fields = (
        "item",
        "quality",
        "chance_percent",
        "quantity_min",
        "quantity_max",
        "required_profession_level",
        "sort_order",
        "is_active",
    )


class RpgResourceTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "code", "title", "resource_type", "required_level", "profession",
        "max_hp", "respawn_seconds", "profession_xp_reward", "drop_item",
        "drop_quantity_min", "drop_quantity_max", "is_active",
    )
    list_filter = ("resource_type", "profession", "is_active", "required_level")
    search_fields = ("code", "title", "description", "drop_item__code", "drop_item__title")
    ordering = ("resource_type", "sort_order", "id")
    inlines = [RpgResourceDropInline]
    fieldsets = (
        ("Основное", {"fields": (
            "code", "title", "description", "resource_type", "profession",
            "required_level", "is_active", "sort_order",
        )}),
        ("Добыча", {"fields": (
            "max_hp", "gather_damage_default", "respawn_seconds",
            "profession_xp_reward",
            "drop_item", "drop_quantity_min", "drop_quantity_max",
        )}),
        ("Визуал / payload", {"fields": ("icon", "sprite_key", "payload_json")}),
    )


class RpgResourceSpawnPointAdmin(admin.ModelAdmin):
    list_display = (
        "code", "map_id", "resource", "x", "y", "radius_pixels",
        "max_alive", "is_cluster", "cluster_size", "is_active",
    )
    list_filter = ("map_id", "resource__resource_type", "resource", "is_cluster", "is_active")
    search_fields = ("code", "map_id", "resource__code", "resource__title")
    ordering = ("map_id", "code")


class RpgResourceWorldInstanceAdmin(admin.ModelAdmin):
    list_display = (
        "instance_key", "map_id", "resource", "status", "current_hp",
        "max_hp", "x", "y", "respawn_at", "depleted_by_character",
    )
    list_filter = ("status", "map_id", "resource__resource_type", "resource")
    search_fields = (
        "instance_key", "map_id", "resource__code", "resource__title",
        "depleted_by_character__name",
    )
    readonly_fields = ("spawned_at", "updated_at")
    ordering = ("map_id", "resource", "id")


class RpgGatherResultLogAdmin(admin.ModelAdmin):
    list_display = (
        "id", "character", "action_type", "status", "resource_instance",
        "gathered_item", "quantity", "damage_done", "error_code", "created_at",
    )
    list_filter = ("action_type", "status", "created_at", "gathered_item")
    search_fields = (
        "character__name", "resource_instance__instance_key",
        "gathered_item__code", "gathered_item__title", "error_code",
    )
    readonly_fields = (
        "character", "resource_instance", "action_type", "status",
        "gathered_item", "quantity", "damage_done", "error_code",
        "payload_json", "created_at",
    )
    ordering = ("-created_at", "-id")


# -----------------------------------------------------------------------------
# RPG v2: NPC, диалоги и квесты — упрощенная админка + редактор нод
# -----------------------------------------------------------------------------

JSON_EMPTY_OBJECT = {}


def _as_json_object(value, *, field_name="JSON"):
    """Безопасный разбор JSON из textarea. Пустое значение = {}."""
    if value is None or value == "":
        return {}

    if isinstance(value, dict):
        return value

    if isinstance(value, list):
        return {"actions": value}

    if isinstance(value, str):
        value = value.strip()
        if not value:
            return {}
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as error:
            raise ValidationError({field_name: f"Некорректный JSON: {error}"})
        if parsed is None:
            return {}
        if isinstance(parsed, list):
            return {"actions": parsed}
        if not isinstance(parsed, dict):
            raise ValidationError({field_name: "JSON должен быть объектом: {}."})
        return parsed

    return value


class RpgSafeJsonForm(forms.ModelForm):
    """
    Делает админку проще и защищает от IntegrityError:
    пустые JSON-поля автоматически превращаются в {}.
    """

    JSON_FIELDS = (
        "conditions_json",
        "actions_json",
        "payload_json",
        "rewards_json",
        "condition_json",
    )

    def clean(self):
        cleaned = super().clean()
        for field_name in self.JSON_FIELDS:
            if field_name in self.fields:
                cleaned[field_name] = _as_json_object(cleaned.get(field_name), field_name=field_name)
        return cleaned


class RpgJsonTextarea(forms.Textarea):
    def __init__(self, *args, **kwargs):
        attrs = kwargs.setdefault("attrs", {})
        attrs.setdefault("rows", 4)
        attrs.setdefault("style", "font-family: monospace; min-width: 520px;")
        super().__init__(*args, **kwargs)


class RpgSimpleAdminMixin:
    form = RpgSafeJsonForm
    formfield_overrides = {}

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name.endswith("_json") or db_field.name in {"rewards_json", "payload_json", "conditions_json", "actions_json"}:
            kwargs["widget"] = RpgJsonTextarea
        return super().formfield_for_dbfield(db_field, request, **kwargs)


class RpgNpcSpawnPointInline(admin.TabularInline):
    model = RpgNpcSpawnPoint
    extra = 0
    fields = ("code", "map_id", "x", "y", "direction", "is_dynamic", "is_active")


class RpgNpcDialogueLinkInline(RpgSimpleAdminMixin, admin.TabularInline):
    model = RpgNpcDialogueLink
    extra = 0
    fields = ("dialogue", "is_default", "priority", "is_active")
    show_change_link = True


class RpgQuestStartInline(admin.TabularInline):
    model = RpgQuest
    fk_name = "start_npc"
    extra = 0
    fields = ("code", "title", "finish_npc", "is_active")
    show_change_link = True


class RpgQuestFinishInline(admin.TabularInline):
    model = RpgQuest
    fk_name = "finish_npc"
    extra = 0
    fields = ("code", "title", "start_npc", "is_active")
    show_change_link = True


class RpgNpcTemplateAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "title", "role", "default_dialogue", "spawns_count", "is_interactable", "is_active")
    list_filter = ("role", "is_interactable", "is_active", "faction")
    search_fields = ("code", "title", "description")
    inlines = [RpgNpcSpawnPointInline, RpgNpcDialogueLinkInline, RpgQuestStartInline, RpgQuestFinishInline]
    fieldsets = (
        ("1. Основное", {"fields": ("code", "title", "subtitle", "description", "role", "default_dialogue", "is_active")}),
        ("2. Где и как взаимодействовать", {"fields": ("interaction_radius", "is_interactable", "is_attackable", "behavior_type", "faction")}),
        ("3. Визуал", {"fields": ("sprite_key", "avatar_key", "icon"), "classes": ("collapse",)}),
        ("4. Расширенные данные", {"fields": ("base_level", "aggro_radius", "is_unique", "payload_json"), "classes": ("collapse",)}),
    )

    def spawns_count(self, obj):
        return obj.spawn_points.count()
    spawns_count.short_description = "Спавны"


class RpgNpcFactionAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "title", "is_hostile_to_player")
    search_fields = ("code", "title", "description")


class RpgNpcSpawnPointAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "map_id", "npc", "x", "y", "is_dynamic", "is_active")
    list_filter = ("map_id", "is_dynamic", "is_active", "npc__role")
    search_fields = ("code", "map_id", "npc__code", "npc__title")
    fieldsets = (
        ("Основное", {"fields": ("code", "npc", "map_id", "x", "y", "direction", "is_active")}),
        ("Расширенное", {"fields": ("spawn_radius_pixels", "is_dynamic", "respawn_seconds", "payload_json"), "classes": ("collapse",)}),
    )


class RpgDialogueChoiceInline(RpgSimpleAdminMixin, admin.TabularInline):
    model = RpgDialogueChoice
    fk_name = "node"
    extra = 0
    fields = ("text", "next_node", "sort_order", "conditions_json", "actions_json", "close_dialogue", "is_active")


class RpgDialogueNodeInline(RpgSimpleAdminMixin, admin.TabularInline):
    model = RpgDialogueNode
    extra = 0
    fields = ("code", "title", "node_type", "npc_text", "sort_order", "is_active")
    show_change_link = True


class RpgDialogueAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "title", "start_node", "nodes_count", "node_editor_link", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "title", "description")
    inlines = [RpgDialogueNodeInline]
    readonly_fields = ("node_editor_big_link", "created_at", "updated_at")
    fieldsets = (
        ("1. Диалог", {"fields": ("code", "title", "description", "start_node", "is_active", "node_editor_big_link")}),
        ("2. Расширенное", {"fields": ("version", "payload_json"), "classes": ("collapse",)}),
        ("Служебное", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def get_urls(self):
        return [
            path("<int:dialogue_id>/nodes/", self.admin_site.admin_view(self.node_editor_view), name="rpg_rpgdialogue_nodes"),
        ] + super().get_urls()

    def nodes_count(self, obj):
        return obj.nodes.count()
    nodes_count.short_description = "Ноды"

    def _node_editor_url(self, obj):
        return reverse(f"{self.admin_site.name}:rpg_rpgdialogue_nodes", args=[obj.pk])

    def node_editor_link(self, obj):
        return format_html('<a class="button" href="{}">Редактор нод</a>', self._node_editor_url(obj))
    node_editor_link.short_description = "Редактор"

    def node_editor_big_link(self, obj):
        if not obj.pk:
            return "Сохрани диалог, потом откроется редактор нод."
        return format_html(
            '<p><a class="button" style="padding:8px 14px;background:#0d6efd;color:white;border-radius:5px;" href="{}">Открыть простой редактор нод</a></p>'
            '<p style="color:#999;">В нём можно быстро создать узлы, ответы и действия выдачи/сдачи квеста без длинной админки.</p>',
            self._node_editor_url(obj),
        )
    node_editor_big_link.short_description = "Простой редактор"

    def node_editor_view(self, request, dialogue_id: int):
        dialogue = get_object_or_404(RpgDialogue, pk=dialogue_id)

        def admin_change_url(model_name, object_id):
            return reverse(f"{self.admin_site.name}:rpg_{model_name}_change", args=[object_id])

        def admin_add_url(model_name):
            return reverse(f"{self.admin_site.name}:rpg_{model_name}_add")

        if request.method == "POST":
            action = request.POST.get("_action", "")
            try:
                if action == "create_node":
                    code = (request.POST.get("code") or "").strip()
                    if not code:
                        raise ValidationError("Укажи код ноды.")
                    node = RpgDialogueNode.objects.create(
                        dialogue=dialogue,
                        code=code,
                        title=(request.POST.get("title") or "").strip(),
                        npc_text=(request.POST.get("npc_text") or "").strip(),
                        node_type=request.POST.get("node_type") or "text",
                        sort_order=int(request.POST.get("sort_order") or 100),
                        conditions_json=_as_json_object(request.POST.get("conditions_json"), field_name="conditions_json"),
                        actions_json=_as_json_object(request.POST.get("actions_json"), field_name="actions_json"),
                        payload_json={},
                        is_active=bool(request.POST.get("is_active", "1")),
                    )
                    if not dialogue.start_node_id:
                        dialogue.start_node = node
                        dialogue.save(update_fields=["start_node", "updated_at"])
                    messages.success(request, "Нода создана.")

                elif action == "update_node":
                    node = get_object_or_404(RpgDialogueNode, pk=request.POST.get("node_id"), dialogue=dialogue)
                    node.code = (request.POST.get("code") or node.code).strip()
                    node.title = (request.POST.get("title") or "").strip()
                    node.npc_text = (request.POST.get("npc_text") or "").strip()
                    node.node_type = request.POST.get("node_type") or node.node_type
                    node.sort_order = int(request.POST.get("sort_order") or node.sort_order or 100)
                    node.conditions_json = _as_json_object(request.POST.get("conditions_json"), field_name="conditions_json")
                    node.actions_json = _as_json_object(request.POST.get("actions_json"), field_name="actions_json")
                    node.is_active = bool(request.POST.get("is_active"))
                    node.save()
                    messages.success(request, "Нода сохранена.")

                elif action == "set_start_node":
                    node = get_object_or_404(RpgDialogueNode, pk=request.POST.get("node_id"), dialogue=dialogue)
                    dialogue.start_node = node
                    dialogue.save(update_fields=["start_node", "updated_at"])
                    messages.success(request, "Стартовая нода обновлена.")

                elif action == "create_choice":
                    node = get_object_or_404(RpgDialogueNode, pk=request.POST.get("node_id"), dialogue=dialogue)
                    next_node_id = request.POST.get("next_node") or None
                    RpgDialogueChoice.objects.create(
                        node=node,
                        text=(request.POST.get("text") or "").strip(),
                        next_node_id=next_node_id,
                        sort_order=int(request.POST.get("sort_order") or 100),
                        conditions_json=_as_json_object(request.POST.get("conditions_json"), field_name="conditions_json"),
                        actions_json=_as_json_object(request.POST.get("actions_json"), field_name="actions_json"),
                        close_dialogue=bool(request.POST.get("close_dialogue")),
                        is_active=True,
                    )
                    messages.success(request, "Ответ создан.")

                elif action == "update_choice":
                    choice = get_object_or_404(RpgDialogueChoice, pk=request.POST.get("choice_id"), node__dialogue=dialogue)
                    choice.text = (request.POST.get("text") or "").strip()
                    choice.next_node_id = request.POST.get("next_node") or None
                    choice.sort_order = int(request.POST.get("sort_order") or choice.sort_order or 100)
                    choice.conditions_json = _as_json_object(request.POST.get("conditions_json"), field_name="conditions_json")
                    choice.actions_json = _as_json_object(request.POST.get("actions_json"), field_name="actions_json")
                    choice.close_dialogue = bool(request.POST.get("close_dialogue"))
                    choice.is_active = bool(request.POST.get("is_active"))
                    choice.save()
                    messages.success(request, "Ответ сохранён.")

                elif action == "delete_choice":
                    choice = get_object_or_404(RpgDialogueChoice, pk=request.POST.get("choice_id"), node__dialogue=dialogue)
                    choice.delete()
                    messages.success(request, "Ответ удалён.")

                elif action == "quick_quest_choice":
                    node = get_object_or_404(RpgDialogueNode, pk=request.POST.get("node_id"), dialogue=dialogue)
                    quest_code = (request.POST.get("quest_code") or "").strip()
                    choice_text = (request.POST.get("choice_text") or "Я помогу").strip()
                    if not quest_code:
                        raise ValidationError("Укажи код квеста.")
                    RpgDialogueChoice.objects.create(
                        node=node,
                        text=choice_text,
                        sort_order=100,
                        conditions_json={"all": [{"type": "quest_status", "quest_code": quest_code, "status": "not_started"}]},
                        actions_json={"actions": [{"type": "start_quest", "quest_code": quest_code}]},
                        close_dialogue=False,
                        is_active=True,
                    )
                    messages.success(request, "Ответ для выдачи квеста создан.")

            except Exception as error:
                messages.error(request, str(error))
            return redirect(request.path)

        nodes = list(dialogue.nodes.all().order_by("sort_order", "id"))
        choices_by_node = {
            node.id: list(node.choices.all().order_by("sort_order", "id"))
            for node in nodes
        }
        node_options = ''.join(
            f'<option value="{node.id}">{node.code} — {node.title or "без названия"}</option>'
            for node in nodes
        )

        def json_text(value):
            return json.dumps(value or {}, ensure_ascii=False, indent=2)

        styles = """
        <style>
        body { font-family: Arial, sans-serif; background:#111; color:#eee; padding: 18px; }
        a { color:#8cc8ff; }
        .top { display:flex; gap:12px; align-items:center; margin-bottom:18px; }
        .button, button { background:#2463eb; color:white; border:0; border-radius:5px; padding:7px 11px; cursor:pointer; text-decoration:none; }
        .button.gray { background:#444; }
        .button.green, button.green { background:#1f8f47; }
        .button.red, button.red { background:#9a2525; }
        .grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap:16px; }
        .card { background:#1b1b1b; border:1px solid #333; border-radius:10px; padding:14px; }
        .start { border-color:#d69e2e; box-shadow:0 0 0 1px #d69e2e inset; }
        input, select, textarea { background:#0f0f0f; color:#eee; border:1px solid #444; border-radius:5px; padding:6px; width:100%; box-sizing:border-box; }
        textarea { min-height:72px; font-family:monospace; }
        label { display:block; font-size:12px; color:#aaa; margin:8px 0 3px; }
        .row { display:grid; grid-template-columns: 1fr 1fr; gap:8px; }
        .choice { border-top:1px solid #333; padding-top:10px; margin-top:10px; }
        .small { font-size:12px; color:#999; }
        .new-node { border:1px dashed #555; }
        .quest-box { background:#21170b; border:1px solid #6b4a20; padding:8px; border-radius:8px; margin-top:10px; }
        </style>
        """

        html = [styles]
        html.append(f"""
        <div class="top">
            <a class="button gray" href="{reverse(f'{self.admin_site.name}:rpg_rpgdialogue_change', args=[dialogue.pk])}">← Назад к диалогу</a>
            <a class="button gray" href="{admin_add_url('rpgdialoguenode')}?dialogue={dialogue.pk}">+ Нода через обычную админку</a>
            <h2 style="margin:0;">Редактор нод: {dialogue.title} [{dialogue.code}]</h2>
        </div>
        <p class="small">Подсказка: для простого диалога ставь JSON-поля как <code>{{}}</code>. Для выдачи квеста используй блок "Быстрый ответ: выдать квест".</p>
        <div class="grid">
        """)

        html.append(f"""
        <div class="card new-node">
            <h3>+ Создать ноду</h3>
            <form method="post">
                <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                <input type="hidden" name="_action" value="create_node">
                <div class="row">
                    <div><label>Код</label><input name="code" placeholder="start / quest_offer" required></div>
                    <div><label>Название</label><input name="title" placeholder="Приветствие"></div>
                </div>
                <label>Текст NPC</label><textarea name="npc_text" placeholder="Привет, путник..."></textarea>
                <div class="row">
                    <div><label>Тип</label><select name="node_type"><option value="text">Текст</option><option value="end">Конец</option><option value="action">Действие</option><option value="check">Проверка</option></select></div>
                    <div><label>Порядок</label><input type="number" name="sort_order" value="100"></div>
                </div>
                <label>Условия входа</label><textarea name="conditions_json">{{}}</textarea>
                <label>Действия ноды</label><textarea name="actions_json">{{}}</textarea>
                <p><button class="green" type="submit">Создать ноду</button></p>
            </form>
        </div>
        """)

        for node in nodes:
            start_class = " start" if dialogue.start_node_id == node.id else ""
            html.append(f"""
            <div class="card{start_class}">
                <h3>{node.code} {"★ старт" if dialogue.start_node_id == node.id else ""}</h3>
                <form method="post">
                    <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                    <input type="hidden" name="_action" value="update_node">
                    <input type="hidden" name="node_id" value="{node.id}">
                    <div class="row">
                        <div><label>Код</label><input name="code" value="{node.code}"></div>
                        <div><label>Название</label><input name="title" value="{node.title}"></div>
                    </div>
                    <label>Текст NPC</label><textarea name="npc_text">{node.npc_text}</textarea>
                    <div class="row">
                        <div><label>Тип</label><select name="node_type">
                            {''.join(f'<option value="{v}" {"selected" if node.node_type == v else ""}>{label}</option>' for v, label in RpgDialogueNode._meta.get_field('node_type').choices)}
                        </select></div>
                        <div><label>Порядок</label><input type="number" name="sort_order" value="{node.sort_order}"></div>
                    </div>
                    <label><input style="width:auto;" type="checkbox" name="is_active" {"checked" if node.is_active else ""}> Активна</label>
                    <label>Условия входа</label><textarea name="conditions_json">{json_text(node.conditions_json)}</textarea>
                    <label>Действия ноды</label><textarea name="actions_json">{json_text(node.actions_json)}</textarea>
                    <p>
                        <button class="green" type="submit">Сохранить ноду</button>
                        <a class="button gray" href="{admin_change_url('rpgdialoguenode', node.id)}">Обычная админка</a>
                    </p>
                </form>
                <form method="post" style="display:inline;">
                    <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                    <input type="hidden" name="_action" value="set_start_node">
                    <input type="hidden" name="node_id" value="{node.id}">
                    <button type="submit">Сделать стартовой</button>
                </form>

                <div class="quest-box">
                    <b>Быстрый ответ: выдать квест</b>
                    <form method="post">
                        <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                        <input type="hidden" name="_action" value="quick_quest_choice">
                        <input type="hidden" name="node_id" value="{node.id}">
                        <div class="row">
                            <div><label>Текст ответа</label><input name="choice_text" value="Я помогу"></div>
                            <div><label>Код квеста</label><input name="quest_code" placeholder="first_wolves / 12"></div>
                        </div>
                        <p><button type="submit">Добавить выдачу квеста</button></p>
                    </form>
                </div>

                <h4>Ответы игрока</h4>
            """)
            for choice in choices_by_node.get(node.id, []):
                next_options = '<option value="">— нет —</option>' + ''.join(
                    f'<option value="{n.id}" {"selected" if choice.next_node_id == n.id else ""}>{n.code}</option>'
                    for n in nodes
                )
                html.append(f"""
                <div class="choice">
                    <form method="post">
                        <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                        <input type="hidden" name="_action" value="update_choice">
                        <input type="hidden" name="choice_id" value="{choice.id}">
                        <label>Ответ</label><input name="text" value="{choice.text}">
                        <div class="row">
                            <div><label>Следующая нода</label><select name="next_node">{next_options}</select></div>
                            <div><label>Порядок</label><input type="number" name="sort_order" value="{choice.sort_order}"></div>
                        </div>
                        <label>Условия показа</label><textarea name="conditions_json">{json_text(choice.conditions_json)}</textarea>
                        <label>Действия выбора</label><textarea name="actions_json">{json_text(choice.actions_json)}</textarea>
                        <label><input style="width:auto;" type="checkbox" name="close_dialogue" {"checked" if choice.close_dialogue else ""}> Закрыть диалог после выбора</label>
                        <label><input style="width:auto;" type="checkbox" name="is_active" {"checked" if choice.is_active else ""}> Активен</label>
                        <button class="green" type="submit">Сохранить ответ</button>
                    </form>
                    <form method="post" style="margin-top:4px;">
                        <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                        <input type="hidden" name="_action" value="delete_choice">
                        <input type="hidden" name="choice_id" value="{choice.id}">
                        <button class="red" type="submit" onclick="return confirm('Удалить ответ?')">Удалить ответ</button>
                    </form>
                </div>
                """)
            html.append(f"""
                <div class="choice">
                    <b>+ Новый ответ</b>
                    <form method="post">
                        <input type="hidden" name="csrfmiddlewaretoken" value="{request.META.get('CSRF_COOKIE', '')}">
                        <input type="hidden" name="_action" value="create_choice">
                        <input type="hidden" name="node_id" value="{node.id}">
                        <label>Ответ игрока</label><input name="text" placeholder="Кто ты? / Я помогу / До свидания" required>
                        <div class="row">
                            <div><label>Следующая нода</label><select name="next_node"><option value="">— нет —</option>{node_options}</select></div>
                            <div><label>Порядок</label><input type="number" name="sort_order" value="100"></div>
                        </div>
                        <label>Условия показа</label><textarea name="conditions_json">{{}}</textarea>
                        <label>Действия выбора</label><textarea name="actions_json">{{}}</textarea>
                        <label><input style="width:auto;" type="checkbox" name="close_dialogue"> Закрыть диалог</label>
                        <p><button class="green" type="submit">Создать ответ</button></p>
                    </form>
                </div>
            </div>
            """)

        html.append("</div>")
        return HttpResponse("\n".join(html))


class RpgDialogueNodeAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("dialogue", "code", "title", "node_type", "choices_count", "sort_order", "is_active")
    list_filter = ("node_type", "is_active", "dialogue")
    search_fields = ("dialogue__code", "code", "title", "npc_text")
    inlines = [RpgDialogueChoiceInline]
    fieldsets = (
        ("1. Реплика NPC", {"fields": ("dialogue", "code", "title", "node_type", "npc_text", "sort_order", "is_active")}),
        ("2. Условия / действия", {"fields": ("conditions_json", "actions_json"), "classes": ("collapse",)}),
        ("3. Визуал", {"fields": ("portrait_key", "emotion", "x", "y"), "classes": ("collapse",)}),
    )

    def choices_count(self, obj):
        return obj.choices.count()
    choices_count.short_description = "Ответы"


class RpgDialogueChoiceAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("node", "text", "next_node", "sort_order", "close_dialogue", "is_active")
    list_filter = ("is_active", "close_dialogue", "node__dialogue")
    search_fields = ("node__dialogue__code", "node__code", "text")
    fieldsets = (
        ("1. Ответ игрока", {"fields": ("node", "text", "next_node", "sort_order", "close_dialogue", "is_active")}),
        ("2. Условия / действия", {"fields": ("conditions_json", "actions_json")}),
    )


class RpgNpcDialogueLinkAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("npc_template", "dialogue", "priority", "is_default", "is_active")
    list_filter = ("is_default", "is_active", "npc_template__role")
    search_fields = ("npc_template__code", "npc_template__title", "dialogue__code", "dialogue__title")


class RpgNpcShopItemInline(admin.TabularInline):
    model = RpgNpcShopItem
    extra = 0
    fields = ("item_template", "price", "stock", "required_level", "sort_order", "is_active")


class RpgNpcShopAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "title", "npc_template", "currency_code", "sell_to_player", "buy_from_player", "is_active")
    list_filter = ("currency_code", "sell_to_player", "buy_from_player", "is_active")
    search_fields = ("code", "title", "npc_template__code", "npc_template__title")
    inlines = [RpgNpcShopItemInline]


class RpgNpcShopItemAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("shop", "item_template", "price", "stock", "required_level", "is_active", "sort_order")
    list_filter = ("is_active", "required_level", "item_template__rarity")
    search_fields = ("shop__code", "item_template__code", "item_template__title")


class RpgPlayerFlagAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("character", "key", "updated_at")
    search_fields = ("character__name", "key")
    readonly_fields = ("created_at", "updated_at")


class RpgQuestObjectiveInline(RpgSimpleAdminMixin, admin.TabularInline):
    model = RpgQuestObjective
    extra = 0
    fields = ("objective_type", "target_code", "target_count", "title", "sort_order", "is_active")
    show_change_link = True


class RpgQuestAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("code", "title", "quest_type", "start_npc", "finish_npc", "objectives_count", "is_active")
    list_filter = ("quest_type", "is_repeatable", "is_active", "required_level")
    search_fields = ("code", "title", "subtitle", "description", "start_npc__title", "finish_npc__title")
    inlines = [RpgQuestObjectiveInline]
    readonly_fields = ("created_at", "updated_at", "dialogue_action_examples")
    fieldsets = (
        ("1. Основное", {"fields": ("code", "title", "subtitle", "description", "quest_type", "is_active")}),
        ("2. NPC", {"fields": ("start_npc", "finish_npc", "dialogue_action_examples")}),
        ("3. Условия и награды", {"fields": ("required_level", "conditions_json", "rewards_json")}),
        ("4. Расширенное", {"fields": ("sort_order", "is_repeatable", "repeat_cooldown_hours", "is_auto_complete", "payload_json"), "classes": ("collapse",)}),
        ("Служебное", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def objectives_count(self, obj):
        return obj.objectives.count()
    objectives_count.short_description = "Цели"

    def dialogue_action_examples(self, obj):
        if not obj.pk:
            return "Сохрани квест, чтобы увидеть примеры действий."
        start = {"actions": [{"type": "start_quest", "quest_code": obj.code}]}
        finish = {"actions": [{"type": "finish_quest", "quest_code": obj.code}]}
        cond_start = {"all": [{"type": "quest_status", "quest_code": obj.code, "status": "not_started"}]}
        cond_finish = {"all": [{"type": "quest_ready_to_finish", "quest_code": obj.code}]}
        return format_html(
            '<div style="font-family:monospace;white-space:pre-wrap;background:#111;color:#eee;padding:10px;border-radius:6px;">'
            '<b>Действия выбора для выдачи:</b>\n{}\n\n'
            '<b>Условия показа выдачи:</b>\n{}\n\n'
            '<b>Действия выбора для сдачи:</b>\n{}\n\n'
            '<b>Условия показа сдачи:</b>\n{}'
            '</div>',
            json.dumps(start, ensure_ascii=False, indent=2),
            json.dumps(cond_start, ensure_ascii=False, indent=2),
            json.dumps(finish, ensure_ascii=False, indent=2),
            json.dumps(cond_finish, ensure_ascii=False, indent=2),
        )
    dialogue_action_examples.short_description = "Примеры для диалога"


class RpgQuestObjectiveAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("quest", "objective_type", "target_code", "target_count", "title", "is_required", "is_active", "sort_order")
    list_filter = ("objective_type", "is_required", "is_active")
    search_fields = ("quest__code", "quest__title", "target_code", "title", "description")
    fieldsets = (
        ("Цель", {"fields": ("quest", "objective_type", "target_code", "target_count", "title", "description", "is_active")}),
        ("Расширенное", {"fields": ("sort_order", "is_required", "conditions_json", "payload_json"), "classes": ("collapse",)}),
    )


class RpgCharacterQuestObjectiveInline(admin.TabularInline):
    model = RpgCharacterQuestObjective
    extra = 0
    fields = ("objective", "current_count", "required_count", "is_completed")


class RpgCharacterQuestAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("character", "quest", "status", "started_at", "completed_at", "updated_at")
    list_filter = ("status", "quest__quest_type", "started_at", "completed_at")
    search_fields = ("character__name", "quest__code", "quest__title")
    inlines = [RpgCharacterQuestObjectiveInline]


class RpgCharacterQuestObjectiveAdmin(RpgSimpleAdminMixin, admin.ModelAdmin):
    list_display = ("character_quest", "objective", "current_count", "required_count", "is_completed", "updated_at")
    list_filter = ("is_completed", "objective__objective_type")
    search_fields = ("character_quest__character__name", "character_quest__quest__code", "objective__title")


class RpgCraftingIngredientInline(admin.TabularInline):
    model = RpgCraftingIngredient
    extra = 1
    fields = ("item", "quantity", "sort_order")
    autocomplete_fields = ("item",)


class RpgCraftingRecipeAdmin(admin.ModelAdmin):
    list_display = (
        "code", "title", "result_item", "result_quantity", "profession",
        "required_profession_level", "required_station_type", "success_chance_percent",
        "profession_xp_reward", "is_active", "sort_order",
    )
    list_filter = ("is_active", "profession", "required_station_type", "result_item__item_type", "result_item__rarity")
    search_fields = ("code", "title", "description", "result_item__code", "result_item__title")
    autocomplete_fields = ("result_item", "profession", "required_station_type")
    inlines = [RpgCraftingIngredientInline]
    ordering = ("sort_order", "required_profession_level", "code")
    fieldsets = (
        ("Основное", {"fields": ("code", "title", "description", "is_active", "sort_order")}),
        ("Результат", {"fields": ("result_item", "result_quantity")}),
        ("Требования", {"fields": ("profession", "required_profession_level", "required_station_type")}),
        ("Баланс", {"fields": ("craft_time_seconds", "success_chance_percent", "profession_xp_reward", "character_xp_reward")}),
        ("Payload", {"fields": ("payload_json",), "classes": ("collapse",)}),
    )


class RpgCraftingStationTypeAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("code", "title", "description")
    ordering = ("sort_order", "code")


class RpgCraftingStationSpawnPointAdmin(admin.ModelAdmin):
    list_display = ("code", "map_id", "station_type", "x", "y", "interaction_radius", "is_active")
    list_filter = ("map_id", "station_type", "is_active")
    search_fields = ("code", "map_id", "station_type__code", "station_type__title", "title_override")
    autocomplete_fields = ("station_type",)
    ordering = ("map_id", "station_type", "code")


class RpgCraftingResultLogAdmin(admin.ModelAdmin):
    list_display = ("id", "character", "recipe", "station_spawn", "status", "result_item", "quantity", "error_code", "created_at")
    list_filter = ("status", "created_at", "recipe", "result_item")
    search_fields = ("character__name", "recipe__code", "recipe__title", "result_item__code", "error_code")
    readonly_fields = ("character", "recipe", "station_spawn", "status", "result_item", "quantity", "error_code", "payload_json", "created_at")
    ordering = ("-created_at", "-id")


PORTAL_REGISTRATIONS = [
    (RpgSkill, RpgSkillAdmin),
    (RpgStatusEffectTemplate, RpgStatusEffectTemplateAdmin),
    (RpgCharacterStatusEffect, RpgCharacterStatusEffectAdmin),
    (RpgItemTemplate, RpgItemTemplateAdmin),
    (RpgItemAllowedSlot, RpgItemAllowedSlotAdmin),
    (RpgItemSocketTemplate, RpgItemSocketTemplateAdmin),
    (RpgInventoryItemSocket, RpgInventoryItemSocketAdmin),
    (RpgSocketGemTemplate, RpgSocketGemTemplateAdmin),
    (RpgSocketGemBonus, RpgSocketGemBonusAdmin),
    (RpgSocketSetBonus, RpgSocketSetBonusAdmin),
    (RpgItemStatusEffect, RpgItemStatusEffectAdmin),
    (RpgSkillStatusEffect, RpgSkillStatusEffectAdmin),
    (RpgItemSkillModifier, RpgItemSkillModifierAdmin),
    (RpgWeaponSkillSlot, RpgWeaponSkillSlotAdmin),

    (RpgNpcFaction, RpgNpcFactionAdmin),
    (RpgNpcTemplate, RpgNpcTemplateAdmin),
    (RpgNpcSpawnPoint, RpgNpcSpawnPointAdmin),
    (RpgNpcDialogueLink, RpgNpcDialogueLinkAdmin),
    (RpgDialogue, RpgDialogueAdmin),
    (RpgDialogueNode, RpgDialogueNodeAdmin),
    (RpgDialogueChoice, RpgDialogueChoiceAdmin),
    (RpgNpcShop, RpgNpcShopAdmin),
    (RpgNpcShopItem, RpgNpcShopItemAdmin),
    (RpgQuest, RpgQuestAdmin),
    (RpgQuestObjective, RpgQuestObjectiveAdmin),
    (RpgCharacterQuest, RpgCharacterQuestAdmin),
    (RpgCharacterQuestObjective, RpgCharacterQuestObjectiveAdmin),
    (RpgPlayerFlag, RpgPlayerFlagAdmin),

    (RpgCharacterAppearance, RpgCharacterAppearanceAdmin),

    (RpgCharacter, RpgCharacterAdmin),
    (RpgCharacterProfession, RpgCharacterProfessionAdmin),
    (RpgInventoryItem, RpgInventoryItemAdmin),
    (RpgEquippedItem, RpgEquippedItemAdmin),
    (RpgInventoryTransaction, RpgInventoryTransactionAdmin),

    (RpgPvpProfile, RpgPvpProfileAdmin),
    (RpgPvpZoneRule, RpgPvpZoneRuleAdmin),
    (RpgPvpKillLog, RpgPvpKillLogAdmin),

    (RpgPlayerTrade, RpgPlayerTradeAdmin),
    (RpgPlayerTradeItem, RpgPlayerTradeItemAdmin),

    (RpgMobTemplate, RpgMobTemplateAdmin),
    (RpgMobSkillSlot, RpgMobSkillSlotAdmin),
    (RpgMobStatusEffect, RpgMobStatusEffectAdmin),
    (RpgMobSpawnPoint, RpgMobSpawnPointAdmin),
    (RpgMobWorldInstance, RpgMobWorldInstanceAdmin),
    (RpgMobLootDrop, RpgMobLootDropAdmin),
    (RpgPveBattleResultLog, RpgPveBattleResultLogAdmin),

    (RpgProfession, RpgProfessionAdmin),
    (RpgResourceDrop, RpgResourceDropAdmin),
    (RpgResourceTemplate, RpgResourceTemplateAdmin),
    (RpgResourceSpawnPoint, RpgResourceSpawnPointAdmin),
    (RpgResourceWorldInstance, RpgResourceWorldInstanceAdmin),
    (RpgGatherResultLog, RpgGatherResultLogAdmin),

    (RpgCraftingStationType, RpgCraftingStationTypeAdmin),
    (RpgCraftingStationSpawnPoint, RpgCraftingStationSpawnPointAdmin),
    (RpgCraftingRecipe, RpgCraftingRecipeAdmin),
    (RpgCraftingResultLog, RpgCraftingResultLogAdmin),
]

if RpgWorldDrop is not None:
    PORTAL_REGISTRATIONS.append((RpgWorldDrop, RpgWorldDropAdmin))


MODERATOR_REGISTRATIONS = [
    (RpgSkill, RpgSkillAdmin),
    (RpgStatusEffectTemplate, RpgStatusEffectTemplateAdmin),
    (RpgCharacterStatusEffect, RpgCharacterStatusEffectAdmin),
    (RpgItemTemplate, RpgItemTemplateAdmin),
    (RpgItemAllowedSlot, RpgItemAllowedSlotAdmin),
    (RpgItemSocketTemplate, RpgItemSocketTemplateAdmin),
    (RpgInventoryItemSocket, RpgInventoryItemSocketAdmin),
    (RpgSocketGemTemplate, RpgSocketGemTemplateAdmin),
    (RpgSocketGemBonus, RpgSocketGemBonusAdmin),
    (RpgSocketSetBonus, RpgSocketSetBonusAdmin),
    (RpgItemStatusEffect, RpgItemStatusEffectAdmin),
    (RpgSkillStatusEffect, RpgSkillStatusEffectAdmin),
    (RpgItemSkillModifier, RpgItemSkillModifierAdmin),
    (RpgWeaponSkillSlot, RpgWeaponSkillSlotAdmin),

    (RpgCharacterAppearance, RpgCharacterAppearanceAdmin),

    # Нужно для autocomplete_fields в RpgInventoryItemSocketAdmin:
    # inventory_item и inserted_gem_inventory_item ссылаются на RpgInventoryItem.
    (RpgInventoryItem, RpgInventoryItemAdmin),

    (RpgPvpZoneRule, RpgPvpZoneRuleAdmin),
    (RpgNpcFaction, RpgNpcFactionAdmin),
    (RpgNpcTemplate, RpgNpcTemplateAdmin),
    (RpgNpcSpawnPoint, RpgNpcSpawnPointAdmin),
    (RpgNpcDialogueLink, RpgNpcDialogueLinkAdmin),
    (RpgDialogue, RpgDialogueAdmin),
    (RpgDialogueNode, RpgDialogueNodeAdmin),
    (RpgDialogueChoice, RpgDialogueChoiceAdmin),
    (RpgNpcShop, RpgNpcShopAdmin),
    (RpgNpcShopItem, RpgNpcShopItemAdmin),
    (RpgQuest, RpgQuestAdmin),
    (RpgQuestObjective, RpgQuestObjectiveAdmin),

    (RpgMobTemplate, RpgMobTemplateAdmin),
    (RpgMobSkillSlot, RpgMobSkillSlotAdmin),
    (RpgMobStatusEffect, RpgMobStatusEffectAdmin),
    (RpgMobSpawnPoint, RpgMobSpawnPointAdmin),
    (RpgMobLootDrop, RpgMobLootDropAdmin),

    (RpgProfession, RpgProfessionAdmin),
    (RpgResourceTemplate, RpgResourceTemplateAdmin),
    (RpgResourceSpawnPoint, RpgResourceSpawnPointAdmin),

    (RpgCraftingStationType, RpgCraftingStationTypeAdmin),
    (RpgCraftingStationSpawnPoint, RpgCraftingStationSpawnPointAdmin),
    (RpgCraftingRecipe, RpgCraftingRecipeAdmin),
    (RpgCraftingResultLog, RpgCraftingResultLogAdmin),
]


for model, admin_class in PORTAL_REGISTRATIONS:
    safe_register(portal_admin_site, model, admin_class)

if moderator_admin_site is not None:
    for model, admin_class in MODERATOR_REGISTRATIONS:
        safe_register(moderator_admin_site, model, admin_class)


# RPG World Events v2 admin registration
register_world_event_admin(
    portal_admin_site=portal_admin_site,
    moderator_admin_site=moderator_admin_site,
    safe_register=safe_register,
)


# RPG2 party admin registration
register_party_admin(
    portal_admin_site=portal_admin_site,
    moderator_admin_site=moderator_admin_site,
    safe_register=safe_register,
)
# RPG2 rift (разломы) admin registration
register_rift_admin(
    portal_admin_site=portal_admin_site,
    moderator_admin_site=moderator_admin_site,
    safe_register=safe_register,
)
register_knowledge_admin(
    portal_admin_site=portal_admin_site,
    moderator_admin_site=moderator_admin_site,
    safe_register=safe_register,
)
