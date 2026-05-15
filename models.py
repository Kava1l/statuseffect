from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


class RpgDamageType(models.TextChoices):
    PHYSICAL = "physical", "Физический"
    FIRE = "fire", "Огонь"
    ICE = "ice", "Лед"
    LIGHTNING = "lightning", "Молния"
    POISON = "poison", "Яд"
    HOLY = "holy", "Святой"
    DARK = "dark", "Тьма"
    HEALING = "healing", "Лечение"


class RpgResourceType(models.TextChoices):
    NONE = "none", "Без ресурса"
    MANA = "mana", "Мана"
    STAMINA = "stamina", "Выносливость"
    HEALTH = "health", "Здоровье"


class RpgSkillTargetType(models.TextChoices):
    SELF = "self", "На себя"
    ENEMY_SINGLE = "enemy_single", "Один враг"
    ENEMY_AREA = "enemy_area", "Область по врагам"
    ALLY_SINGLE = "ally_single", "Один союзник"
    ALLY_AREA = "ally_area", "Область по союзникам"
    POINT = "point", "Точка на карте"


class RpgScalingStat(models.TextChoices):
    NONE = "none", "Без скейла"
    STRENGTH = "strength", "Сила"
    AGILITY = "agility", "Ловкость"
    INTELLIGENCE = "intelligence", "Интеллект"
    VITALITY = "vitality", "Живучесть"
    WISDOM = "wisdom", "Мудрость"
    LUCK = "luck", "Удача"
    ATTACK_POWER = "attack_power", "Сила атаки"
    MAGIC_POWER = "magic_power", "Магическая сила"
    DEFENSE = "defense", "Защита"
    RESISTANCE = "resistance", "Сопротивление"


class RpgItemType(models.TextChoices):
    WEAPON = "weapon", "Оружие"
    ARMOR = "armor", "Броня"
    ACCESSORY = "accessory", "Аксессуар"
    CONSUMABLE = "consumable", "Расходник"
    MATERIAL = "material", "Материал"
    GEM = "gem", "Камень / кристалл"
    QUEST = "quest", "Квестовый предмет"
    OTHER = "other", "Другое"


class RpgWeaponType(models.TextChoices):
    SWORD = "sword", "Меч"
    ONE_HANDED_SWORD = "one_handed_sword", "Одноручный меч"
    TWO_HANDED_SWORD = "two_handed_sword", "Двуручный меч"
    DAGGER = "dagger", "Кинжал"
    BOW = "bow", "Лук"
    CROSSBOW = "crossbow", "Арбалет"
    STAFF = "staff", "Посох"
    AXE = "axe", "Топор"
    SPEAR = "spear", "Копье"
    MACE = "mace", "Булава"
    WAND = "wand", "Жезл"
    SHIELD = "shield", "Щит"


class RpgAttackShape(models.TextChoices):
    ARC = "arc", "Дуга / сектор"
    LINE = "line", "Линия"
    PROJECTILE = "projectile", "Снаряд / выстрел"
    AREA = "area", "Область"


class RpgArmorWeight(models.TextChoices):
    NONE = "none", "Нет"
    CLOTH = "cloth", "Тканевая"
    LIGHT = "light", "Легкая"
    MEDIUM = "medium", "Средняя"
    HEAVY = "heavy", "Тяжелая"


class RpgRarity(models.TextChoices):
    COMMON = "common", "Обычный"
    UNCOMMON = "uncommon", "Необычный"
    RARE = "rare", "Редкий"
    EPIC = "epic", "Эпический"
    LEGENDARY = "legendary", "Легендарный"
    MYTHIC = "mythic", "Мифический"


class RpgEquipmentSlot(models.TextChoices):
    MAIN_HAND = "main_hand", "Основная рука"
    OFF_HAND = "off_hand", "Вторая рука"

    HEAD = "head", "Голова"
    CHEST = "chest", "Тело"
    LEGS = "legs", "Ноги"
    HANDS = "hands", "Руки"
    FEET = "feet", "Ступни"
    SHOULDERS = "shoulders", "Плечи"
    BACK = "back", "Плащ"

    NECK = "neck", "Ожерелье"
    RING_1 = "ring_1", "Кольцо I"
    RING_2 = "ring_2", "Кольцо II"
    TRINKET_1 = "trinket_1", "Талисман I"
    TRINKET_2 = "trinket_2", "Талисман II"

    RELIC = "relic", "Реликвия"


class RpgInventoryItemStatus(models.TextChoices):
    ACTIVE = "active", "В инвентаре"
    EQUIPPED = "equipped", "Надето"
    SOLD = "sold", "Продано"
    DELETED = "deleted", "Удалено"


class RpgInventoryTransactionType(models.TextChoices):
    ADMIN_GRANT = "admin_grant", "Выдано админом"
    LOOT = "loot", "Добыча"
    QUEST = "quest", "Квест"
    SHOP = "shop", "Магазин"
    CRAFT = "craft", "Крафт"
    CONSUME = "consume", "Использование"
    EQUIP = "equip", "Экипировка"
    UNEQUIP = "unequip", "Снятие"
    DELETE = "delete", "Удаление"
    TRADE = "trade", "Обмен"
    SOCKET_INSERT = "socket_insert", "Вставка камня"
    SOCKET_EXTRACT = "socket_extract", "Извлечение камня"
    SOCKET_UNLOCK = "socket_unlock", "Открытие сокета"
    GEM_UPGRADE = "gem_upgrade", "Улучшение камня"


class RpgStatusEffectType(models.TextChoices):
    BUFF = "buff", "Бафф"
    DEBUFF = "debuff", "Дебафф"
    DOT = "dot", "Периодический урон"
    HOT = "hot", "Периодическое лечение"
    STATUS = "status", "Статусный эффект"


class RpgStatusEffectTargetType(models.TextChoices):
    SELF = "self", "На себя"
    ENEMY = "enemy", "На врага"
    ALLY = "ally", "На союзника"
    MOB = "mob", "На моба"
    AREA = "area", "Область"


class RpgItemStatusEffectTrigger(models.TextChoices):
    ON_USE = "on_use", "При использовании"
    WHILE_EQUIPPED = "while_equipped", "Пока надет"
    ON_HIT = "on_hit", "При попадании"


class RpgSocketColor(models.TextChoices):
    RED = "red", "Красный"
    BLUE = "blue", "Синий"
    GREEN = "green", "Зелёный"
    YELLOW = "yellow", "Жёлтый"
    PURPLE = "purple", "Фиолетовый"
    WHITE = "white", "Белый"
    BLACK = "black", "Чёрный"


class RpgSocketGemType(models.TextChoices):
    CRYSTAL = "crystal", "Кристалл"
    STONE = "stone", "Камень"
    RUNE = "rune", "Руна"
    SHARD = "shard", "Осколок"
    CORE = "core", "Ядро"
    CATALYST = "catalyst", "Катализатор"


class RpgSocketBonusValueType(models.TextChoices):
    FLAT = "flat", "Плоский бонус"
    PERCENT = "percent", "Процент"


class RpgSocketBonusStat(models.TextChoices):
    STRENGTH = "strength", "Сила"
    AGILITY = "agility", "Ловкость"
    INTELLIGENCE = "intelligence", "Интеллект"
    VITALITY = "vitality", "Живучесть"
    WISDOM = "wisdom", "Мудрость"
    LUCK = "luck", "Удача"
    MAX_HP = "max_hp", "Макс. HP"
    MAX_MANA = "max_mana", "Макс. мана"
    MAX_STAMINA = "max_stamina", "Макс. выносливость"
    ATTACK_POWER = "attack_power", "Сила атаки"
    MAGIC_POWER = "magic_power", "Магическая сила"
    DEFENSE = "defense", "Защита"
    RESISTANCE = "resistance", "Сопротивление"
    SPEED = "speed", "Скорость"
    CRIT_CHANCE = "crit_chance", "Крит шанс"
    DODGE_CHANCE = "dodge_chance", "Уклонение"


class RpgProfession(models.Model):
    code = models.SlugField(max_length=50, unique=True, verbose_name="Код")
    title = models.CharField(max_length=120, verbose_name="Название")
    description = models.TextField(blank=True, default="", verbose_name="Описание")

    max_level = models.PositiveIntegerField(
        default=100,
        verbose_name="Макс. уровень",
    )

    stat_points_per_level = models.PositiveIntegerField(
        default=1,
        verbose_name="Очков статов профессии за уровень",
    )

    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")
    is_active = models.BooleanField(default=True, verbose_name="Активна")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлена")

    class Meta:
        db_table = "rpg2_profession"
        verbose_name = "RPG2: профессия"
        verbose_name_plural = "RPG2: профессии"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.title} ({self.code})"



class RpgCharacterAppearance(models.Model):
    """
    Внешность RPG-персонажа.

    Важно:
    - не класс;
    - не профессия;
    - не даёт статы;
    - отвечает только за визуал в Phaser.
    """

    code = models.SlugField(max_length=80, unique=True, verbose_name="Код")
    title = models.CharField(max_length=120, verbose_name="Название")

    preview_image = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Превью",
        help_text="Путь к картинке для окна выбора. Можно временно оставить пустым.",
    )

    atlas_key = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Phaser atlas key",
        help_text="Например: char_skin_001",
    )

    atlas_json = models.CharField(
        max_length=255,
        verbose_name="Atlas JSON",
        help_text="Например: /static/rpg/assets/characters/skin_001/atlas.json",
    )

    atlas_base_path = models.CharField(
        max_length=255,
        verbose_name="Atlas base path",
        help_text="Например: /static/rpg/assets/characters/skin_001",
    )

    default_frame = models.CharField(
        max_length=100,
        default="avatar1.png",
        verbose_name="Кадр по умолчанию",
        help_text="Для текущего теста: avatar1.png или avatar2.png",
    )

    animations_json = models.JSONField(
        blank=True,
        default=dict,
        verbose_name="Анимации",
        help_text=(
            "JSON с анимациями персонажа. Поддерживает кадры atlas и отдельные картинки. "
            "Пример: {'idle_down': {'type': 'atlas', 'frames': ['idle_0.png']}, "
            "'walk_down': {'type': 'images', 'frames': [{'key': 'walk_0', 'url': '/static/.../walk_0.png'}]}}"
        ),
    )

    width = models.PositiveIntegerField(default=32, verbose_name="Ширина")
    height = models.PositiveIntegerField(default=32, verbose_name="Высота")

    is_default = models.BooleanField(default=False, verbose_name="По умолчанию")
    is_active = models.BooleanField(default=True, verbose_name="Активна")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлена")

    class Meta:
        db_table = "rpg2_character_appearance"
        verbose_name = "RPG2: внешность персонажа"
        verbose_name_plural = "RPG2: внешности персонажей"
        ordering = ["sort_order", "id"]
        indexes = [
            models.Index(fields=["is_active", "sort_order"], name="rpg2_appearance_active_idx"),
        ]

    def __str__(self):
        return f"{self.title} [{self.code}]"


class RpgCharacter(models.Model):
    """
    Полностью отдельный RPG-персонаж для новой системы.

    Важно:
    - не использует старые ProgressProfile / UserOwnedItem / UserEquippedItem;
    - связан только с пользователем сайта;
    - таблица специально названа rpg2_character, чтобы не пересекаться
      со старыми RPG/adventure/store-таблицами.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rpg2_characters",
        verbose_name="Пользователь",
    )

    name = models.CharField(max_length=100, verbose_name="Имя персонажа")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    appearance = models.ForeignKey(
        "rpg.RpgCharacterAppearance",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="characters",
        verbose_name="Внешность",
        help_text="Только визуал. Не влияет на статы, навыки и баланс.",
    )
    level = models.PositiveIntegerField(default=1, verbose_name="Уровень")
    total_xp = models.PositiveIntegerField(default=0, verbose_name="Всего XP")
    free_stat_points = models.PositiveIntegerField(default=0, verbose_name="Свободные очки статов")
    profession_free_points = models.PositiveIntegerField(default=0, verbose_name="Свободные очки профессий")
    profession_levels = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Уровни профессий",
        help_text="Формат: {'fishing': 1}",
    )


    # Базовые характеристики
    base_strength = models.PositiveIntegerField(default=5, verbose_name="Сила")
    base_agility = models.PositiveIntegerField(default=5, verbose_name="Ловкость")
    base_intelligence = models.PositiveIntegerField(default=5, verbose_name="Интеллект")
    base_vitality = models.PositiveIntegerField(default=5, verbose_name="Живучесть")
    base_wisdom = models.PositiveIntegerField(default=5, verbose_name="Мудрость")
    base_luck = models.PositiveIntegerField(default=5, verbose_name="Удача")

    # Текущие ресурсы
    current_hp = models.PositiveIntegerField(default=100, verbose_name="Текущее HP")
    current_mana = models.PositiveIntegerField(default=50, verbose_name="Текущая мана")
    current_stamina = models.PositiveIntegerField(default=50, verbose_name="Текущая выносливость")

    nakama_user_id = models.CharField(
        max_length=80,
        blank=True,
        default="",
        verbose_name="Nakama user id",
        help_text="Пока можно оставить пустым. Пригодится позже для связи с Nakama.",
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_character"
        verbose_name = "RPG2: персонаж"
        verbose_name_plural = "RPG2: персонажи"
        ordering = ["user", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "name"],
                name="rpg2_unique_character_name_per_user",
            )
        ]
        indexes = [
            models.Index(fields=["user", "is_active"], name="rpg2_char_user_active_idx"),
            models.Index(fields=["level"], name="rpg2_char_level_idx"),
        ]

    def __str__(self):
        return f"{self.name} [{self.user}]"

    def get_equipped_inventory_items(self):
        return RpgInventoryItem.objects.filter(
            equipped_slots__character=self,
            status=RpgInventoryItemStatus.EQUIPPED,
        ).select_related("item")


    def get_socketed_gem_inventory_items(self, *, parent_inventory_item=None):
        from .socket_services import get_socketed_gem_inventory_items
        return get_socketed_gem_inventory_items(self, parent_inventory_item=parent_inventory_item)

    def get_socketed_gem_bonuses(self):
        from .socket_services import get_socketed_gem_bonuses
        return get_socketed_gem_bonuses(self)

    def get_equipment_bonuses(self):
        result = {
            "strength": 0,
            "agility": 0,
            "intelligence": 0,
            "vitality": 0,
            "wisdom": 0,
            "luck": 0,
            "max_hp": 0,
            "max_mana": 0,
            "max_stamina": 0,
            "attack_power": 0,
            "magic_power": 0,
            "defense": 0,
            "resistance": 0,
            "speed": 0,
            "crit_chance": 0,
            "dodge_chance": 0,
        }

        for inv_item in self.get_equipped_inventory_items():
            item = inv_item.item
            result["strength"] += item.bonus_strength
            result["agility"] += item.bonus_agility
            result["intelligence"] += item.bonus_intelligence
            result["vitality"] += item.bonus_vitality
            result["wisdom"] += item.bonus_wisdom
            result["luck"] += item.bonus_luck
            result["max_hp"] += item.bonus_max_hp
            result["max_mana"] += item.bonus_max_mana
            result["max_stamina"] += item.bonus_max_stamina
            result["attack_power"] += item.bonus_attack_power
            result["magic_power"] += item.bonus_magic_power
            result["defense"] += item.bonus_defense
            result["resistance"] += item.bonus_resistance
            result["speed"] += item.bonus_speed
            result["crit_chance"] += item.bonus_crit_chance
            result["dodge_chance"] += item.bonus_dodge_chance

        return result

    def get_active_status_effects(self):
        now = timezone.now()
        return (
            self.character_status_effects
            .select_related("template", "template__granted_skill")
            .filter(template__is_active=True)
            .filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=now))
        )

    def get_status_effect_bonuses(self):
        flat = {
            "strength": 0,
            "agility": 0,
            "intelligence": 0,
            "vitality": 0,
            "wisdom": 0,
            "luck": 0,
            "max_hp": 0,
            "max_mana": 0,
            "max_stamina": 0,
            "attack_power": 0,
            "magic_power": 0,
            "defense": 0,
            "resistance": 0,
            "speed": 0,
            "crit_chance": 0,
            "dodge_chance": 0,
        }
        percent = {key: 0 for key in flat}

        def modifier_sources(effect):
            sources = []
            modifiers = effect.stat_modifiers_json or {}
            if isinstance(modifiers, dict):
                sources.append(modifiers)

            payload = effect.effect_payload_json or {}
            if isinstance(payload, dict):
                if any(key in payload for key in ("stats", "flat_stats", "flatStats", "percent_stats", "percentStats")):
                    sources.append(payload)

                for section_key in ("buff", "debuff"):
                    section = payload.get(section_key)
                    if isinstance(section, dict):
                        sources.append(section)

            return sources

        def apply_effect_modifiers(effect, level, stacks):
            multiplier = level * stacks

            for modifiers in modifier_sources(effect):
                for source_key, target in (("stats", flat), ("flat_stats", flat), ("flatStats", flat), ("percent_stats", percent), ("percentStats", percent)):
                    values = modifiers.get(source_key)
                    if not isinstance(values, dict):
                        continue

                    for stat_key, raw_value in values.items():
                        if stat_key not in target:
                            continue
                        try:
                            target[stat_key] += int(raw_value) * multiplier
                        except (TypeError, ValueError):
                            continue

        for active_effect in self.get_active_status_effects():
            template = active_effect.template
            level = max(1, int(active_effect.level or 1))
            stacks = max(1, int(active_effect.stack_count or 1))
            apply_effect_modifiers(template, level, stacks)

        for inv_item in self.get_equipped_inventory_items().prefetch_related("item__status_effect_links__effect"):
            for link in inv_item.item.status_effect_links.all():
                if (
                    not link.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                    or not link.effect.is_active
                ):
                    continue

                level = max(1, int(link.level or 1))
                stacks = max(1, int(link.stack_count or 1))
                apply_effect_modifiers(link.effect, level, stacks)



        for gem_item in self.get_socketed_gem_inventory_items().prefetch_related("item__status_effect_links__effect"):
            for link in gem_item.item.status_effect_links.all():
                if (
                    not link.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                    or not link.effect.is_active
                ):
                    continue

                level = max(1, int(link.level or 1))
                stacks = max(1, int(link.stack_count or 1))
                apply_effect_modifiers(link.effect, level, stacks)

        return {
            "flat": flat,
            "percent": percent,
        }

    def build_total_stats(self):
        bonuses = self.get_equipment_bonuses()
        status_bonuses = self.get_status_effect_bonuses()
        status_flat = status_bonuses["flat"]
        status_percent = status_bonuses["percent"]
        gem_bonuses = self.get_socketed_gem_bonuses()
        gem_flat = gem_bonuses["flat"]
        gem_percent = gem_bonuses["percent"]

        strength = self.base_strength + bonuses["strength"] + status_flat["strength"] + gem_flat["strength"]
        agility = self.base_agility + bonuses["agility"] + status_flat["agility"] + gem_flat["agility"]
        intelligence = self.base_intelligence + bonuses["intelligence"] + status_flat["intelligence"] + gem_flat["intelligence"]
        vitality = self.base_vitality + bonuses["vitality"] + status_flat["vitality"] + gem_flat["vitality"]
        wisdom = self.base_wisdom + bonuses["wisdom"] + status_flat["wisdom"] + gem_flat["wisdom"]
        luck = self.base_luck + bonuses["luck"] + status_flat["luck"] + gem_flat["luck"]

        result = {
            "level": self.level,

            "strength": strength,
            "agility": agility,
            "intelligence": intelligence,
            "vitality": vitality,
            "wisdom": wisdom,
            "luck": luck,

            "max_hp": 100 + vitality * 10 + bonuses["max_hp"] + status_flat["max_hp"] + gem_flat["max_hp"],
            "max_mana": 50 + intelligence * 8 + wisdom * 4 + bonuses["max_mana"] + status_flat["max_mana"] + gem_flat["max_mana"],
            "max_stamina": 50 + vitality * 4 + agility * 3 + bonuses["max_stamina"] + status_flat["max_stamina"] + gem_flat["max_stamina"],

            "attack_power": strength * 2 + agility + bonuses["attack_power"] + status_flat["attack_power"] + gem_flat["attack_power"],
            "magic_power": intelligence * 2 + wisdom + bonuses["magic_power"] + status_flat["magic_power"] + gem_flat["magic_power"],
            "defense": vitality * 2 + bonuses["defense"] + status_flat["defense"] + gem_flat["defense"],
            "resistance": wisdom * 2 + bonuses["resistance"] + status_flat["resistance"] + gem_flat["resistance"],
            "speed": agility * 2 + bonuses["speed"] + status_flat["speed"] + gem_flat["speed"],

            "crit_chance": luck // 2 + bonuses["crit_chance"] + status_flat["crit_chance"] + gem_flat["crit_chance"],
            "dodge_chance": agility // 3 + bonuses["dodge_chance"] + status_flat["dodge_chance"] + gem_flat["dodge_chance"],
        }

        total_percent = {key: int(status_percent.get(key, 0) or 0) + int(gem_percent.get(key, 0) or 0) for key in result}
        for stat_key, percent_value in total_percent.items():
            if stat_key not in result or not percent_value:
                continue
            result[stat_key] = int(round(result[stat_key] * (1 + percent_value / 100)))

        result["max_hp"] = max(1, result["max_hp"])
        result["max_mana"] = max(0, result["max_mana"])
        result["max_stamina"] = max(0, result["max_stamina"])
        result["attack_power"] = max(0, result["attack_power"])
        result["magic_power"] = max(0, result["magic_power"])
        result["defense"] = max(0, result["defense"])
        result["resistance"] = max(0, result["resistance"])
        result["speed"] = max(0, result["speed"])
        result["crit_chance"] = min(50, max(0, result["crit_chance"]))
        result["dodge_chance"] = min(50, max(0, result["dodge_chance"]))

        return result

    def _serialize_item_status_effect_link(self, link, source):
        from .effect_schema import enrich_status_effect_spec, resolve_proc_chance_percent

        effect = link.effect
        level = max(1, int(link.level or 1))
        stacks = max(1, int(link.stack_count or 1))
        duration = link.duration_seconds
        if duration is None:
            duration = effect.build_duration_seconds(level)
        proc_chance = resolve_proc_chance_percent({"proc_chance_percent": link.proc_chance_percent})

        template_payload = {
            "id": effect.id,
            "code": effect.code,
            "title": effect.title,
            "description": effect.description,
            "effect_type": effect.effect_type,
            "effectType": effect.effect_type,
            "target_type": effect.target_type,
            "targetType": effect.target_type,
            "max_level": effect.max_level,
            "maxLevel": effect.max_level,
            "max_stacks": effect.max_stacks,
            "maxStacks": effect.max_stacks,
            "base_duration_seconds": effect.base_duration_seconds,
            "baseDurationSeconds": effect.base_duration_seconds,
            "duration_per_level_seconds": effect.duration_per_level_seconds,
            "durationPerLevelSeconds": effect.duration_per_level_seconds,
            "tick_interval_seconds": effect.tick_interval_seconds,
            "tickIntervalSeconds": effect.tick_interval_seconds,
            "stat_modifiers_json": effect.stat_modifiers_json or {},
            "statModifiersJson": effect.stat_modifiers_json or {},
            "effect_payload_json": effect.effect_payload_json or {},
            "effectPayloadJson": effect.effect_payload_json or {},
            "visual_json": effect.visual_json or {},
            "visualJson": effect.visual_json or {},
            "icon": effect.icon,
        }
        application_target = "mob"
        target_type = str(effect.target_type or "").lower()
        if target_type in {"ally", "self"}:
            application_target = "player"
        if source in {"equipment", "socket_gem_equipped"}:
            application_target = "player"

        return enrich_status_effect_spec({
            "code": effect.code,
            "status_effect_code": effect.code,
            "statusEffectCode": effect.code,
            "title": effect.title,
            "description": effect.description,
            "effect_type": effect.effect_type,
            "effectType": effect.effect_type,
            "target_type": effect.target_type,
            "targetType": effect.target_type,
            "level": level,
            "stack_count": stacks,
            "stackCount": stacks,
            "proc_chance_percent": proc_chance,
            "procChancePercent": proc_chance,
            "trigger": link.trigger,
            "trigger_label": link.get_trigger_display(),
            "triggerLabel": link.get_trigger_display(),
            "source": source,
            "application_target": application_target,
            "applicationTarget": application_target,
            "target_entity": application_target,
            "targetEntity": application_target,
            "remaining_ms": int(duration) * 1000 if int(duration or 0) > 0 else None,
            "remainingMs": int(duration) * 1000 if int(duration or 0) > 0 else None,
            "duration_seconds": int(duration or 0),
            "durationSeconds": int(duration or 0),
            "tick_interval_seconds": effect.tick_interval_seconds,
            "tickIntervalSeconds": effect.tick_interval_seconds,
            "stat_modifiers_json": effect.stat_modifiers_json or {},
            "statModifiersJson": effect.stat_modifiers_json or {},
            "effect_payload_json": effect.effect_payload_json or {},
            "effectPayloadJson": effect.effect_payload_json or {},
            "visual_json": effect.visual_json or {},
            "visualJson": effect.visual_json or {},
            "effect": template_payload,
            "template": template_payload,
        })

    def _serialize_skill_status_effect_link(self, link, source):
        effect = link.effect
        if not effect or not effect.is_active or effect.granted_skill_id:
            return None

        level = max(1, int(link.level or 1))
        stacks = max(1, int(link.stack_count or 1))
        duration = link.duration_seconds
        if duration is None:
            duration = effect.build_duration_seconds(level)

        template_payload = {
            "id": effect.id,
            "code": effect.code,
            "title": effect.title,
            "description": effect.description,
            "effect_type": effect.effect_type,
            "effectType": effect.effect_type,
            "target_type": effect.target_type,
            "targetType": effect.target_type,
            "max_level": effect.max_level,
            "maxLevel": effect.max_level,
            "max_stacks": effect.max_stacks,
            "maxStacks": effect.max_stacks,
            "base_duration_seconds": effect.base_duration_seconds,
            "baseDurationSeconds": effect.base_duration_seconds,
            "duration_per_level_seconds": effect.duration_per_level_seconds,
            "durationPerLevelSeconds": effect.duration_per_level_seconds,
            "tick_interval_seconds": effect.tick_interval_seconds,
            "tickIntervalSeconds": effect.tick_interval_seconds,
            "stat_modifiers_json": effect.stat_modifiers_json or {},
            "statModifiersJson": effect.stat_modifiers_json or {},
            "effect_payload_json": effect.effect_payload_json or {},
            "effectPayloadJson": effect.effect_payload_json or {},
            "visual_json": effect.visual_json or {},
            "visualJson": effect.visual_json or {},
            "icon": effect.icon,
        }

        application_target = "mob"
        target_type = str(effect.target_type or "").lower()
        if target_type in {"ally", "self"}:
            application_target = "player"

        return {
            "code": effect.code,
            "status_effect_code": effect.code,
            "statusEffectCode": effect.code,
            "title": effect.title,
            "description": effect.description,
            "effect_type": effect.effect_type,
            "effectType": effect.effect_type,
            "target_type": effect.target_type,
            "targetType": effect.target_type,
            "level": level,
            "stack_count": stacks,
            "stackCount": stacks,
            "proc_chance_percent": max(0, min(100, int(link.proc_chance_percent or 0))),
            "procChancePercent": max(0, min(100, int(link.proc_chance_percent or 0))),
            "trigger": "skill_hit",
            "trigger_label": "При попадании навыком",
            "triggerLabel": "При попадании навыком",
            "source": source,
            "application_target": application_target,
            "applicationTarget": application_target,
            "target_entity": application_target,
            "targetEntity": application_target,
            "remaining_ms": int(duration) * 1000 if int(duration or 0) > 0 else None,
            "remainingMs": int(duration) * 1000 if int(duration or 0) > 0 else None,
            "duration_seconds": int(duration or 0),
            "durationSeconds": int(duration or 0),
            "tick_interval_seconds": effect.tick_interval_seconds,
            "tickIntervalSeconds": effect.tick_interval_seconds,
            "stat_modifiers_json": effect.stat_modifiers_json or {},
            "statModifiersJson": effect.stat_modifiers_json or {},
            "effect_payload_json": effect.effect_payload_json or {},
            "effectPayloadJson": effect.effect_payload_json or {},
            "visual_json": effect.visual_json or {},
            "visualJson": effect.visual_json or {},
            "effect": template_payload,
            "template": template_payload,
        }

    def _serialize_item_skill_modifier_status_effect(self, modifier, item):
        effect = modifier.added_status_effect
        if not effect or not effect.is_active or effect.granted_skill_id:
            return None

        level = max(1, int(modifier.level or 1))
        stacks = max(1, int(modifier.stack_count or 1))
        duration = modifier.duration_seconds
        if duration is None:
            duration = effect.build_duration_seconds(level)

        spec = self._serialize_skill_status_effect_link(
            type("SkillStatusEffectSpec", (), {
                "effect": effect,
                "level": level,
                "stack_count": stacks,
                "proc_chance_percent": modifier.proc_chance_percent,
                "duration_seconds": duration,
            })(),
            source="item_skill_modifier",
        )
        if spec:
            spec["item_code"] = item.code
            spec["item_title"] = item.title
            spec["modifier_id"] = modifier.id
            spec["modifierId"] = modifier.id
        return spec

    def _merge_skill_effect_json(self, base, patch):
        if not isinstance(base, dict):
            base = {}
        if not isinstance(patch, dict):
            return dict(base)

        result = dict(base)
        for key, value in patch.items():
            if key in {"status_effects_on_hit", "statusEffectsOnHit"}:
                existing = result.get("status_effects_on_hit") or result.get("statusEffectsOnHit") or []
                if not isinstance(existing, list):
                    existing = [existing]
                incoming = value if isinstance(value, list) else [value]
                merged = [item for item in existing + incoming if item]
                result["status_effects_on_hit"] = merged
                result["statusEffectsOnHit"] = merged
                continue

            current = result.get(key)
            if isinstance(current, dict) and isinstance(value, dict):
                result[key] = self._merge_skill_effect_json(current, value)
            else:
                result[key] = value
        return result

    def _append_skill_effect_specs(self, effect_json, specs):
        clean_specs = [spec for spec in specs if spec]
        if not clean_specs:
            return effect_json

        effect_json = dict(effect_json or {})
        existing = effect_json.get("status_effects_on_hit") or effect_json.get("statusEffectsOnHit") or []
        if not isinstance(existing, list):
            existing = [existing]

        merged = [spec for spec in existing + clean_specs if spec]
        effect_json["status_effects_on_hit"] = merged
        effect_json["statusEffectsOnHit"] = merged
        return effect_json

    def _get_skill_status_effect_specs(self, skill, source="skill"):
        specs = []
        for link in skill.status_effect_links.all():
            if not link.is_active:
                continue
            spec = self._serialize_skill_status_effect_link(link, source=source)
            if spec:
                specs.append(spec)
        return specs

    def _build_equipped_skill_modifiers_by_skill_id(self):
        equipped_items = (
            self.get_equipped_inventory_items()
            .prefetch_related(
                "item__skill_modifiers__skill",
                "item__skill_modifiers__added_status_effect",
                "item__skill_modifiers__added_status_effect__granted_skill",
            )
        )
        modifiers = {}

        for inv_item in equipped_items:
            item = inv_item.item
            for modifier in item.skill_modifiers.all():
                if not modifier.is_active or not modifier.skill.is_active:
                    continue
                modifiers.setdefault(modifier.skill_id, []).append((modifier, item))

        return modifiers

    def _apply_item_skill_modifiers(self, payload, modifiers):
        if not modifiers:
            return payload

        payload = dict(payload)
        effect_json = dict(payload.get("effect_json") or payload.get("effectJson") or {})
        added_status_effects = []
        applied = []

        for modifier, item in sorted(modifiers, key=lambda pair: (pair[0].sort_order, pair[0].id)):
            power = max(0, int(round(float(payload.get("power") or 0) * float(modifier.power_multiplier or 1) + int(modifier.power_delta or 0))))
            resource_cost = max(0, int(round(float(payload.get("resource_cost") or payload.get("resourceCost") or 0) * float(modifier.resource_cost_multiplier or 1) + int(modifier.resource_cost_delta or 0))))
            cooldown = max(0.0, float(payload.get("cooldown_seconds") or payload.get("cooldownSeconds") or 0) * float(modifier.cooldown_multiplier or 1) + float(modifier.cooldown_seconds_delta or 0))
            range_pixels = max(1, int(round(float(payload.get("range_pixels") or payload.get("rangePixels") or 1) * float(modifier.range_multiplier or 1) + int(modifier.range_pixels_delta or 0))))

            payload["power"] = power
            payload["resource_cost"] = resource_cost
            payload["resourceCost"] = resource_cost
            payload["cooldown_seconds"] = cooldown
            payload["cooldownSeconds"] = cooldown
            payload["range_pixels"] = range_pixels
            payload["rangePixels"] = range_pixels

            effect_json = self._merge_skill_effect_json(effect_json, modifier.effect_json_merge or {})

            added_effect = self._serialize_item_skill_modifier_status_effect(modifier, item)
            if added_effect:
                added_status_effects.append(added_effect)

            applied.append({
                "id": modifier.id,
                "item_code": item.code,
                "item_title": item.title,
            })

        effect_json = self._append_skill_effect_specs(effect_json, added_status_effects)
        status_effects = effect_json.get("status_effects_on_hit") or effect_json.get("statusEffectsOnHit") or []
        if not isinstance(status_effects, list):
            status_effects = [status_effects]
        payload["effect_json"] = effect_json
        payload["effectJson"] = effect_json
        payload["status_effects_on_hit"] = status_effects
        payload["statusEffectsOnHit"] = status_effects
        payload["skill_modifiers"] = applied
        payload["skillModifiers"] = applied
        payload["is_modified"] = True
        payload["isModified"] = True
        payload["skill_variant"] = "modified"
        payload["skillVariant"] = "modified"
        payload["modification_label"] = "Модифицирован"
        payload["modificationLabel"] = "Модифицирован"
        self._attach_skill_damage_preview(payload)
        return payload

    def _build_skill_payload_variants(self, payload, modifiers):
        base_payload = dict(payload)

        if not modifiers:
            base_payload["is_modified"] = False
            base_payload["isModified"] = False
            base_payload["skill_variant"] = "base"
            base_payload["skillVariant"] = "base"
            base_payload["modification_label"] = "Обычный"
            base_payload["modificationLabel"] = "Обычный"
            self._attach_skill_damage_preview(base_payload)
            return [base_payload]

        modified_payload = self._apply_item_skill_modifiers(base_payload, modifiers)
        return [modified_payload]

    def _get_skill_preview_scaling_stat(self, payload):
        scaling = str(payload.get("scaling_stat") or payload.get("scalingStat") or RpgScalingStat.NONE)
        if scaling and scaling != RpgScalingStat.NONE:
            return scaling

        damage_type = str(payload.get("damage_type") or payload.get("damageType") or RpgDamageType.PHYSICAL)
        if damage_type == RpgDamageType.PHYSICAL:
            return RpgScalingStat.ATTACK_POWER
        if damage_type == RpgDamageType.HEALING:
            return RpgScalingStat.MAGIC_POWER
        return RpgScalingStat.MAGIC_POWER

    def _attach_skill_damage_preview(self, payload):
        effect_json = dict(payload.get("effect_json") or payload.get("effectJson") or {})
        total_stats = self.build_total_stats()
        damage_type = str(payload.get("damage_type") or payload.get("damageType") or RpgDamageType.PHYSICAL)
        scaling_stat = self._get_skill_preview_scaling_stat(payload)
        scaling_value = int(total_stats.get(scaling_stat) or 0)
        power = int(round(float(payload.get("power") or 0)))
        scaling_multiplier = float(effect_json.get("scaling_multiplier") or effect_json.get("scalingMultiplier") or 0.7)
        flat_bonus = int(round(float(effect_json.get("flat_bonus") or effect_json.get("flatBonus") or effect_json.get("bonus_damage") or effect_json.get("bonusDamage") or 0)))
        estimated = max(0, int(power + scaling_value * scaling_multiplier + flat_bonus))
        stat_label = dict(RpgScalingStat.choices).get(scaling_stat, scaling_stat)
        kind = "Лечение" if damage_type == RpgDamageType.HEALING else "Урон"

        preview = {
            "type": kind.lower(),
            "damage_type": damage_type,
            "damageType": damage_type,
            "base_power": power,
            "basePower": power,
            "scaling_stat": scaling_stat,
            "scalingStat": scaling_stat,
            "scaling_stat_label": stat_label,
            "scalingStatLabel": stat_label,
            "scaling_value": scaling_value,
            "scalingValue": scaling_value,
            "scaling_multiplier": scaling_multiplier,
            "scalingMultiplier": scaling_multiplier,
            "flat_bonus": flat_bonus,
            "flatBonus": flat_bonus,
            "estimated_raw": estimated,
            "estimatedRaw": estimated,
            "character_stats": total_stats,
            "characterStats": total_stats,
        }

        base_description = str(payload.get("description") or "").strip()
        preview_lines = [
            f"Базовый {kind.lower()}: {power}",
            f"{kind} с твоими статами: {estimated} ({stat_label}: {scaling_value}, x{scaling_multiplier:g})",
        ]
        if flat_bonus:
            preview_lines[-1] += f", бонус {flat_bonus}"

        description = "\n".join([line for line in [base_description, *preview_lines] if line])
        payload["description"] = description
        payload["damage_preview"] = preview
        payload["damagePreview"] = preview
        return payload

    def _serialize_skill_payload(self, skill, slot_number, *, source, effect_json=None, status_effects_on_hit=None, extra=None):
        status_effects_on_hit = status_effects_on_hit or []
        effect_json = self._append_skill_effect_specs(effect_json if effect_json is not None else dict(skill.effect_json or {}), status_effects_on_hit)
        payload = {
            "slot_number": slot_number,
            "slotNumber": slot_number,
            "skill_instance_key": f"{source}:{slot_number}:{skill.code}",
            "skillInstanceKey": f"{source}:{slot_number}:{skill.code}",
            "weapon_code": "",
            "weapon_title": "",
            "code": skill.code,
            "skill_code": skill.code,
            "skillCode": skill.code,
            "skill_title": skill.title,
            "title": skill.title,
            "description": skill.description,
            "damage_type": skill.damage_type,
            "damageType": skill.damage_type,
            "target_type": skill.target_type,
            "targetType": skill.target_type,
            "scaling_stat": skill.scaling_stat,
            "scalingStat": skill.scaling_stat,
            "power": skill.power,
            "resource_type": skill.resource_type,
            "resourceType": skill.resource_type,
            "resource_cost": skill.resource_cost,
            "resourceCost": skill.resource_cost,
            "cooldown_seconds": skill.cooldown_seconds,
            "cooldownSeconds": skill.cooldown_seconds,
            "cast_time_seconds": skill.cast_time_seconds,
            "castTimeSeconds": skill.cast_time_seconds,
            "range_pixels": skill.range_pixels,
            "rangePixels": skill.range_pixels,
            "effect_json": effect_json,
            "effectJson": effect_json,
            "status_effects_on_hit": status_effects_on_hit,
            "statusEffectsOnHit": status_effects_on_hit,
            "icon": skill.icon,
            "animation_key": skill.animation_key,
            "animationKey": skill.animation_key,
            "source": source,
        }
        if extra:
            payload.update(extra)
        return payload

    def get_equipped_main_weapon(self):
        main_hand = (
            RpgEquippedItem.objects
            .filter(
                character=self,
                slot_code=RpgEquipmentSlot.MAIN_HAND,
                inventory_item__item__item_type=RpgItemType.WEAPON,
            )
            .exclude(inventory_item__item__weapon_type=RpgWeaponType.SHIELD)
            .select_related("inventory_item__item")
            .first()
        )
        if main_hand:
            return main_hand.inventory_item.item

        off_hand = (
            RpgEquippedItem.objects
            .filter(
                character=self,
                slot_code=RpgEquipmentSlot.OFF_HAND,
                inventory_item__item__item_type=RpgItemType.WEAPON,
            )
            .exclude(inventory_item__item__weapon_type=RpgWeaponType.SHIELD)
            .select_related("inventory_item__item")
            .first()
        )
        return off_hand.inventory_item.item if off_hand else None

    def get_basic_attack_profile(self):
        weapon = self.get_equipped_main_weapon()
        total_stats = self.build_total_stats()
        weapon_type = weapon.weapon_type if weapon else ""
        attack_shape = weapon.get_attack_shape() if weapon else RpgAttackShape.ARC
        attack_range = weapon.get_attack_range_pixels() if weapon else 46
        arc_degrees = weapon.get_attack_arc_degrees() if weapon else 72
        attack_radius = weapon.get_attack_radius_pixels() if weapon else 0
        projectile_speed = weapon.get_projectile_speed_pixels() if weapon else 0
        projectile_size = weapon.get_projectile_size_pixels() if weapon else 0
        animation_key = weapon.get_weapon_animation_key() if weapon else "attack_unarmed"
        effect_json = {
            "attack_shape": attack_shape,
            "attackShape": attack_shape,
            "area_radius_pixels": attack_radius,
            "areaRadiusPixels": attack_radius,
            "radius_pixels": attack_radius,
            "radiusPixels": attack_radius,
            "half_arc_degrees": max(1, int(round(arc_degrees / 2))),
            "halfArcDegrees": max(1, int(round(arc_degrees / 2))),
            "arc_degrees": arc_degrees,
            "arcDegrees": arc_degrees,
            "scaling_multiplier": float(weapon.basic_attack_scaling_multiplier) if weapon else 0.7,
            "scalingMultiplier": float(weapon.basic_attack_scaling_multiplier) if weapon else 0.7,
            "projectile_speed_pixels": projectile_speed,
            "projectileSpeedPixels": projectile_speed,
            "projectile_size_pixels": projectile_size,
            "projectileSizePixels": projectile_size,
            "is_ranged": bool(weapon and weapon.is_ranged_weapon),
            "isRanged": bool(weapon and weapon.is_ranged_weapon),
            "projectile": bool(weapon and weapon.is_ranged_weapon),
        }
        status_effects_on_hit = self.get_basic_attack_status_effects_on_hit()
        target_type = "enemy_area" if attack_shape == RpgAttackShape.AREA else "enemy_single"
        payload = {
            "code": "basic_attack",
            "skill_code": "basic_attack",
            "skillCode": "basic_attack",
            "title": "Обычная атака",
            "skill_title": "Обычная атака",
            "skillTitle": "Обычная атака",
            "description": "",
            "target_type": target_type,
            "targetType": target_type,
            "damage_type": weapon.basic_attack_damage_type if weapon else RpgDamageType.PHYSICAL,
            "damageType": weapon.basic_attack_damage_type if weapon else RpgDamageType.PHYSICAL,
            "scaling_stat": weapon.basic_attack_scaling_stat if weapon else RpgScalingStat.ATTACK_POWER,
            "scalingStat": weapon.basic_attack_scaling_stat if weapon else RpgScalingStat.ATTACK_POWER,
            "power": weapon.get_basic_attack_power(total_stats) if weapon else max(1, int(round((total_stats.get("attack_power") or 1) * 0.35))),
            "resource_type": RpgResourceType.NONE,
            "resourceType": RpgResourceType.NONE,
            "resource_cost": 0,
            "resourceCost": 0,
            "cooldown_seconds": max(0.05, float(weapon.basic_attack_cooldown_seconds)) if weapon else 0.8,
            "cooldownSeconds": max(0.05, float(weapon.basic_attack_cooldown_seconds)) if weapon else 0.8,
            "cast_time_seconds": 0,
            "castTimeSeconds": 0,
            "range_pixels": attack_range,
            "rangePixels": attack_range,
            "area_radius_pixels": attack_radius,
            "areaRadiusPixels": attack_radius,
            "effect_json": effect_json,
            "effectJson": effect_json,
            "status_effects_on_hit": status_effects_on_hit,
            "statusEffectsOnHit": status_effects_on_hit,
            "animation_key": animation_key,
            "animationKey": animation_key,
            "weapon_code": weapon.code if weapon else "",
            "weaponCode": weapon.code if weapon else "",
            "weapon_title": weapon.title if weapon else "",
            "weaponTitle": weapon.title if weapon else "",
            "weapon_type": weapon_type,
            "weaponType": weapon_type,
            "attack_shape": attack_shape,
            "attackShape": attack_shape,
            "is_two_handed": bool(weapon and weapon.uses_both_hands),
            "isTwoHanded": bool(weapon and weapon.uses_both_hands),
            "is_ranged": bool(weapon and weapon.is_ranged_weapon),
            "isRanged": bool(weapon and weapon.is_ranged_weapon),
            "source": "basic_attack",
        }
        self._attach_skill_damage_preview(payload)
        return payload

    def get_basic_attack_status_effects_on_hit(self):
        weapon_slots = [RpgEquipmentSlot.MAIN_HAND, RpgEquipmentSlot.OFF_HAND]
        equipped_weapons = (
            RpgEquippedItem.objects
            .filter(
                character=self,
                slot_code__in=weapon_slots,
                inventory_item__item__item_type=RpgItemType.WEAPON,
            )
            .select_related("inventory_item__item")
            .prefetch_related("inventory_item__item__status_effect_links__effect")
        )

        effects = []
        for equipped in equipped_weapons:
            item = equipped.inventory_item.item
            for link in item.status_effect_links.all():
                if (
                    not link.is_active
                    or not link.effect.is_active
                    or link.effect.granted_skill_id
                    or link.trigger not in {RpgItemStatusEffectTrigger.ON_HIT, RpgItemStatusEffectTrigger.ON_USE}
                ):
                    continue
                effects.append(self._serialize_item_status_effect_link(link, source="weapon_hit"))

            for gem_item in self.get_socketed_gem_inventory_items(parent_inventory_item=equipped.inventory_item).prefetch_related("item__status_effect_links__effect"):
                for link in gem_item.item.status_effect_links.all():
                    if (
                        not link.is_active
                        or not link.effect.is_active
                        or link.effect.granted_skill_id
                        or link.trigger not in {RpgItemStatusEffectTrigger.ON_HIT, RpgItemStatusEffectTrigger.ON_USE}
                    ):
                        continue
                    effects.append(self._serialize_item_status_effect_link(link, source="socket_gem_hit"))

        return effects

    def get_equipped_status_effects(self):
        equipped_items = (
            self.get_equipped_inventory_items()
            .prefetch_related("item__status_effect_links__effect")
        )

        effects = []

        for inv_item in equipped_items:
            item = inv_item.item

            for link in item.status_effect_links.all():
                if (
                    not link.is_active
                    or not link.effect.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                ):
                    continue

                payload = self._serialize_item_status_effect_link(link, source="equipment")
                payload["remaining_ms"] = None
                payload["item_code"] = item.code
                payload["item_title"] = item.title
                effects.append(payload)

        for gem_item in self.get_socketed_gem_inventory_items().prefetch_related("item__status_effect_links__effect"):
            item = gem_item.item
            for link in item.status_effect_links.all():
                if (
                    not link.is_active
                    or not link.effect.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                ):
                    continue

                payload = self._serialize_item_status_effect_link(link, source="socket_gem_equipped")
                payload["remaining_ms"] = None
                payload["item_code"] = item.code
                payload["item_title"] = item.title
                effects.append(payload)

        return effects

    def get_active_weapon_skills(self):
        """
        Возвращает навыки от экипированного оружия.

        По твоей задумке:
        - оружие дает максимум 3 навыка;
        - эти навыки потом Phaser покажет как Q/W/E или 1/2/3.
        """

        weapon_slots = [RpgEquipmentSlot.MAIN_HAND, RpgEquipmentSlot.OFF_HAND]

        equipped_weapons = RpgEquippedItem.objects.filter(
            character=self,
            slot_code__in=weapon_slots,
            inventory_item__item__item_type=RpgItemType.WEAPON,
        ).select_related("inventory_item__item").prefetch_related(
            "inventory_item__item__status_effect_links__effect",
            "inventory_item__item__weapon_skill_slots__skill__status_effect_links__effect",
            "inventory_item__item__weapon_skill_slots__skill__status_effect_links__effect__granted_skill",
        )

        skills = []
        skill_modifiers_by_skill_id = self._build_equipped_skill_modifiers_by_skill_id()

        for equipped in equipped_weapons:
            item = equipped.inventory_item.item
            weapon_hit_effects = [
                self._serialize_item_status_effect_link(link, source="weapon_skill_hit")
                for link in item.status_effect_links.all()
                if (
                    link.is_active
                    and link.effect.is_active
                    and not link.effect.granted_skill_id
                    and link.trigger in {RpgItemStatusEffectTrigger.ON_HIT, RpgItemStatusEffectTrigger.ON_USE}
                )
            ]
            for gem_item in self.get_socketed_gem_inventory_items(parent_inventory_item=equipped.inventory_item).prefetch_related("item__status_effect_links__effect"):
                weapon_hit_effects.extend([
                    self._serialize_item_status_effect_link(link, source="socket_gem_skill_hit")
                    for link in gem_item.item.status_effect_links.all()
                    if (
                        link.is_active
                        and link.effect.is_active
                        and not link.effect.granted_skill_id
                        and link.trigger in {RpgItemStatusEffectTrigger.ON_HIT, RpgItemStatusEffectTrigger.ON_USE}
                    )
                ])

            for slot in item.weapon_skill_slots.select_related("skill").order_by("slot_number"):
                skill_status_effects = self._get_skill_status_effect_specs(slot.skill, source="skill")
                status_effects_on_hit = skill_status_effects + weapon_hit_effects
                payload = self._serialize_skill_payload(
                    slot.skill,
                    slot.slot_number,
                    source="weapon",
                    status_effects_on_hit=status_effects_on_hit,
                    extra={
                        "skill_instance_key": f"weapon:{equipped.id}:{slot.id}:{slot.skill.code}",
                        "skillInstanceKey": f"weapon:{equipped.id}:{slot.id}:{slot.skill.code}",
                        "weapon_code": item.code,
                        "weaponCode": item.code,
                        "weapon_title": item.title,
                        "weaponTitle": item.title,
                        "weapon_type": item.weapon_type,
                        "weaponType": item.weapon_type,
                        "weapon_animation_key": item.get_weapon_animation_key(),
                        "weaponAnimationKey": item.get_weapon_animation_key(),
                        "is_two_handed": item.uses_both_hands,
                        "isTwoHanded": item.uses_both_hands,
                        "is_ranged": item.is_ranged_weapon,
                        "isRanged": item.is_ranged_weapon,
                    },
                )
                skills.extend(self._build_skill_payload_variants(
                    payload,
                    skill_modifiers_by_skill_id.get(slot.skill_id, []),
                ))

        status_skill_keys = set()

        def pick_status_skill_slot(preferred_slot):
            slot_number = int(preferred_slot or 4)
            if 1 <= slot_number <= 6:
                return slot_number

            return 4

        def append_status_effect_skill(effect, active_effect=None, link=None, item=None):
            skill = effect.granted_skill
            if not skill or not skill.is_active:
                return

            status_skill_key = (effect.code, skill.code)
            if status_skill_key in status_skill_keys:
                return

            slot_number = pick_status_skill_slot(effect.skill_slot_number)
            if slot_number is None:
                return

            status_skill_keys.add(status_skill_key)

            skill_status_effects = self._get_skill_status_effect_specs(skill, source="skill")
            effect_json = dict(skill.effect_json or {})
            effect_json.setdefault("granted_by_status_effect", effect.code)

            now = timezone.now()
            remaining_ms = None
            expires_at = None
            source = "status_effect"
            status_effect_id = ""
            status_effect_level = 1

            if active_effect is not None:
                status_effect_level = active_effect.level
                status_effect_id = active_effect.id
                expires_at = active_effect.expires_at
                if active_effect.expires_at:
                    remaining_ms = max(0, int((active_effect.expires_at - now).total_seconds() * 1000))
                effect_json.setdefault("status_effect_level", active_effect.level)
            elif link is not None:
                status_effect_level = link.level
                status_effect_id = f"item_effect:{link.id}"
                source = "equipment_status_effect"
                effect_json.setdefault("status_effect_level", link.level)
                effect_json.setdefault("status_effect_source", "equipment")
                if item is not None:
                    effect_json.setdefault("item_code", item.code)

            payload = self._serialize_skill_payload(
                skill,
                slot_number,
                source=source,
                effect_json=effect_json,
                status_effects_on_hit=skill_status_effects,
                extra={
                    "skill_instance_key": f"{source}:{status_effect_id or effect.id}:{skill.code}",
                    "skillInstanceKey": f"{source}:{status_effect_id or effect.id}:{skill.code}",
                    "icon": skill.icon or effect.icon,
                    "status_effect_code": effect.code,
                    "statusEffectCode": effect.code,
                    "status_effect_title": effect.title,
                    "statusEffectTitle": effect.title,
                    "status_effect_level": status_effect_level,
                    "statusEffectLevel": status_effect_level,
                    "status_effect_id": status_effect_id,
                    "statusEffectId": status_effect_id,
                    "status_effect_expires_at": expires_at.isoformat() if expires_at else None,
                    "statusEffectExpiresAt": expires_at.isoformat() if expires_at else None,
                    "status_effect_remaining_ms": remaining_ms,
                    "statusEffectRemainingMs": remaining_ms,
                },
            )
            skills.extend(self._build_skill_payload_variants(
                payload,
                skill_modifiers_by_skill_id.get(skill.id, []),
            ))

        for active_effect in self.get_active_status_effects().order_by("template__sort_order", "id"):
            template = active_effect.template
            append_status_effect_skill(template, active_effect=active_effect)

        equipped_items = (
            self.get_equipped_inventory_items()
            .prefetch_related("item__status_effect_links__effect__granted_skill")
        )

        for inv_item in equipped_items:
            item = inv_item.item
            for link in item.status_effect_links.all():
                if (
                    not link.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                    or not link.effect.is_active
                ):
                    continue

                append_status_effect_skill(link.effect, link=link, item=item)

        for gem_item in self.get_socketed_gem_inventory_items().prefetch_related("item__status_effect_links__effect__granted_skill"):
            item = gem_item.item
            for link in item.status_effect_links.all():
                if (
                    not link.is_active
                    or link.trigger != RpgItemStatusEffectTrigger.WHILE_EQUIPPED
                    or not link.effect.is_active
                ):
                    continue

                append_status_effect_skill(link.effect, link=link, item=item)

        return skills

class RpgCharacterProfession(models.Model):
    character = models.ForeignKey(
        "rpg.RpgCharacter",
        on_delete=models.CASCADE,
        related_name="profession_progress",
        verbose_name="Персонаж",
    )

    profession = models.ForeignKey(
        "rpg.RpgProfession",
        on_delete=models.PROTECT,
        related_name="character_progress",
        verbose_name="Профессия",
    )

    level = models.PositiveIntegerField(default=1, verbose_name="Уровень профессии")
    total_xp = models.PositiveIntegerField(default=0, verbose_name="Всего XP профессии")
    free_points = models.PositiveIntegerField(default=0, verbose_name="Свободные очки профессии")

    stat_luck = models.PositiveIntegerField(
        default=0,
        verbose_name="Удача добычи",
        help_text="Повышает шанс получить более качественный ресурс.",
    )

    stat_gather_speed = models.PositiveIntegerField(
        default=0,
        verbose_name="Скорость добычи",
        help_text="Повышает урон по ресурсу / скорость добычи.",
    )

    stat_double_loot = models.PositiveIntegerField(
        default=0,
        verbose_name="Шанс x2 добычи",
        help_text="Повышает шанс получить двойной лут.",
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлена")

    class Meta:
        db_table = "rpg2_character_profession"
        verbose_name = "RPG2: профессия персонажа"
        verbose_name_plural = "RPG2: профессии персонажей"
        ordering = ["character", "profession"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "profession"],
                name="rpg2_unique_character_profession",
            )
        ]
        indexes = [
            models.Index(fields=["character"], name="rpg2_char_prof_char_idx"),
            models.Index(fields=["profession"], name="rpg2_char_prof_prof_idx"),
            models.Index(fields=["level"], name="rpg2_char_prof_level_idx"),
        ]

    def __str__(self):
        return f"{self.character.name}: {self.profession.title} ур. {self.level}"

    def build_bonuses(self):
        return {
            "quality_chance_percent": int(self.stat_luck or 0) * 2,
            "gather_speed_percent": int(self.stat_gather_speed or 0) * 5,
            "double_loot_chance_percent": int(self.stat_double_loot or 0) * 2,
        }


class RpgSkill(models.Model):
    code = models.CharField(max_length=80, unique=True, verbose_name="Код навыка")
    title = models.CharField(max_length=120, verbose_name="Название")
    description = models.TextField(blank=True, default="", verbose_name="Описание")

    damage_type = models.CharField(
        max_length=20,
        choices=RpgDamageType.choices,
        default=RpgDamageType.PHYSICAL,
        verbose_name="Тип урона",
    )
    target_type = models.CharField(
        max_length=30,
        choices=RpgSkillTargetType.choices,
        default=RpgSkillTargetType.ENEMY_SINGLE,
        verbose_name="Тип цели",
    )
    scaling_stat = models.CharField(
        max_length=20,
        choices=RpgScalingStat.choices,
        default=RpgScalingStat.NONE,
        verbose_name="От какого стата скейлится",
    )

    power = models.PositiveIntegerField(default=0, verbose_name="Сила навыка")
    resource_type = models.CharField(
        max_length=20,
        choices=RpgResourceType.choices,
        default=RpgResourceType.NONE,
        verbose_name="Ресурс",
    )
    resource_cost = models.PositiveIntegerField(default=0, verbose_name="Стоимость")
    cooldown_seconds = models.FloatField(default=1.0, verbose_name="Кулдаун, сек")
    cast_time_seconds = models.FloatField(default=0.0, verbose_name="Время каста, сек")
    range_pixels = models.PositiveIntegerField(default=64, verbose_name="Дальность в пикселях")

    effect_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Доп. эффект",
        help_text="Например: {'burn_seconds': 5, 'slow_percent': 20}",
    )

    icon = models.CharField(max_length=80, blank=True, default="", verbose_name="Иконка")
    animation_key = models.CharField(max_length=80, blank=True, default="", verbose_name="Ключ анимации")
    is_active = models.BooleanField(default=True, verbose_name="Активен")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_skill"
        verbose_name = "RPG2: навык"
        verbose_name_plural = "RPG2: навыки"
        ordering = ["code"]

    def __str__(self):
        return f"{self.title} [{self.code}]"


class RpgStatusEffectTemplate(models.Model):
    code = models.SlugField(max_length=100, unique=True, verbose_name="Код эффекта")
    title = models.CharField(max_length=140, verbose_name="Название")
    description = models.TextField(blank=True, default="", verbose_name="Описание")
    effect_type = models.CharField(
        max_length=20,
        choices=RpgStatusEffectType.choices,
        default=RpgStatusEffectType.BUFF,
        verbose_name="Тип",
    )
    target_type = models.CharField(
        max_length=20,
        choices=RpgStatusEffectTargetType.choices,
        default=RpgStatusEffectTargetType.SELF,
        verbose_name="Цель",
    )

    max_level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Макс. уровень")
    max_stacks = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Макс. стаков")
    base_duration_seconds = models.PositiveIntegerField(default=30, verbose_name="Базовая длительность, сек")
    duration_per_level_seconds = models.PositiveIntegerField(default=0, verbose_name="+ длительность за уровень, сек")
    extend_duration_chance_percent = models.PositiveIntegerField(
        default=0,
        validators=[MaxValueValidator(100)],
        verbose_name="Шанс продлить при повторе, %",
    )
    level_up_chance_percent = models.PositiveIntegerField(
        default=0,
        validators=[MaxValueValidator(100)],
        verbose_name="Шанс +уровень при повторе, %",
    )
    tick_interval_seconds = models.FloatField(default=0.0, verbose_name="Интервал тика, сек")

    stat_modifiers_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Модификаторы статов",
        help_text="Пример: {'stats': {'attack_power': 8}, 'percent_stats': {'speed': 20}}",
    )
    effect_payload_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Боевой payload",
        help_text="DOT/HOT/control для Nakama: dot, hot, slow_percent, stun_seconds, shield и т.д.",
    )
    grants_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Выдачи",
        help_text="items/events/mobs. Пример: {'items': [{'code': 'bread', 'quantity': 1}]}",
    )
    visual_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Визуал",
        help_text="particle, color, aura, beam/explosion hints для клиента.",
    )

    granted_skill = models.ForeignKey(
        "rpg.RpgSkill",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="granting_status_effects",
        verbose_name="Выдаваемый навык",
        help_text="Если задан, эффект добавит навык в панель. По умолчанию слот 4.",
    )
    skill_slot_number = models.PositiveSmallIntegerField(default=4, validators=[MinValueValidator(1), MaxValueValidator(6)], verbose_name="Слот навыка")

    icon = models.CharField(max_length=80, blank=True, default="", verbose_name="Иконка")
    is_default = models.BooleanField(default=False, verbose_name="Стандартный")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_status_effect_template"
        verbose_name = "RPG2: бафф/дебафф"
        verbose_name_plural = "RPG2: баффы и дебаффы"
        ordering = ["effect_type", "sort_order", "code"]
        indexes = [
            models.Index(fields=["effect_type", "is_active"], name="rpg2_status_type_active_idx"),
            models.Index(fields=["is_default", "sort_order"], name="rpg2_status_default_idx"),
        ]

    def __str__(self):
        return f"{self.title} [{self.code}]"

    def build_duration_seconds(self, level=1):
        level = max(1, int(level or 1))
        return int(self.base_duration_seconds or 0) + max(0, level - 1) * int(self.duration_per_level_seconds or 0)


class RpgSkillStatusEffect(models.Model):
    skill = models.ForeignKey(
        RpgSkill,
        on_delete=models.CASCADE,
        related_name="status_effect_links",
        verbose_name="Навык",
    )
    effect = models.ForeignKey(
        RpgStatusEffectTemplate,
        on_delete=models.PROTECT,
        related_name="skill_links",
        verbose_name="Бафф/дебафф",
    )
    level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Уровень")
    stack_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Стаки")
    proc_chance_percent = models.PositiveIntegerField(
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Шанс срабатывания, %",
    )
    duration_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Длительность override, сек",
        help_text="Пусто = длительность шаблона. 0 = без срока.",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_skill_status_effect"
        verbose_name = "RPG2: эффект навыка"
        verbose_name_plural = "RPG2: эффекты навыков"
        ordering = ["skill", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["skill", "effect"], name="rpg2_unique_skill_status_effect"),
        ]

    def __str__(self):
        return f"{self.skill.code}: {self.effect.code}"

    def clean(self):
        super().clean()

        if self.effect_id and self.effect.granted_skill_id:
            raise ValidationError({"effect": "Навык не может накладывать эффект, который сам выдает навык."})


class RpgCharacterStatusEffect(models.Model):
    character = models.ForeignKey(
        "rpg.RpgCharacter",
        on_delete=models.CASCADE,
        related_name="character_status_effects",
        verbose_name="Персонаж",
    )
    template = models.ForeignKey(
        "rpg.RpgStatusEffectTemplate",
        on_delete=models.PROTECT,
        related_name="active_character_effects",
        verbose_name="Эффект",
    )
    level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Уровень")
    stack_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Стаки")
    source = models.CharField(max_length=80, blank=True, default="", verbose_name="Источник")
    source_payload_json = models.JSONField(default=dict, blank=True, verbose_name="Payload источника")
    started_at = models.DateTimeField(default=timezone.now, verbose_name="Начат")
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="Истекает")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_character_status_effect"
        verbose_name = "RPG2: активный бафф/дебафф"
        verbose_name_plural = "RPG2: активные баффы и дебаффы"
        ordering = ["expires_at", "template__sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["character", "template"], name="rpg2_unique_character_status_effect"),
        ]
        indexes = [
            models.Index(fields=["character", "expires_at"], name="rpg2_char_status_exp_idx"),
            models.Index(fields=["template", "level"], name="rpg2_status_template_level_idx"),
        ]

    def __str__(self):
        return f"{self.character.name}: {self.template.code} ур.{self.level}"

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at <= timezone.now())


class RpgItemTemplate(models.Model):
    """
    Шаблон предмета.

    Это не предмет игрока, а база предметов:
    меч, лук, броня, кольцо, зелье, материал и т.д.
    """

    code = models.CharField(max_length=100, unique=True, verbose_name="Код предмета")
    title = models.CharField(max_length=140, verbose_name="Название")
    description = models.TextField(blank=True, default="", verbose_name="Описание")

    item_type = models.CharField(
        max_length=20,
        choices=RpgItemType.choices,
        default=RpgItemType.OTHER,
        verbose_name="Тип предмета",
    )
    weapon_type = models.CharField(
        max_length=20,
        choices=RpgWeaponType.choices,
        blank=True,
        default="",
        verbose_name="Тип оружия",
    )
    armor_weight = models.CharField(
        max_length=20,
        choices=RpgArmorWeight.choices,
        default=RpgArmorWeight.NONE,
        verbose_name="Тип брони",
    )
    rarity = models.CharField(
        max_length=20,
        choices=RpgRarity.choices,
        default=RpgRarity.COMMON,
        verbose_name="Редкость",
    )

    is_equippable = models.BooleanField(default=False, verbose_name="Можно надеть")
    is_two_handed = models.BooleanField(
        default=False,
        verbose_name="Занимает обе руки",
        help_text="Для двуручного оружия. Луки и арбалеты считаются двуручными автоматически.",
    )
    attack_range_pixels = models.PositiveIntegerField(
        default=0,
        verbose_name="Дальность атаки, px",
        help_text="0 = авто: ближний бой 46, двуручное 70, копье 82, лук/арбалет 260.",
    )
    attack_arc_degrees = models.PositiveIntegerField(
        default=0,
        validators=[MaxValueValidator(360)],
        verbose_name="Ширина зоны атаки, градусы",
        help_text="0 = авто. Для дуги указывается полная ширина сектора.",
    )
    attack_shape = models.CharField(
        max_length=20,
        choices=RpgAttackShape.choices,
        blank=True,
        default="",
        verbose_name="Форма зоны атаки",
    )
    attack_radius_pixels = models.PositiveIntegerField(
        default=0,
        verbose_name="Радиус попадания ЛКМ, px",
        help_text="0 = авто. Для области это радиус AoE, для линии/снаряда - толщина/радиус попадания.",
    )
    basic_attack_power = models.PositiveIntegerField(
        default=0,
        verbose_name="Сила ЛКМ",
        help_text="0 = авто: средний базовый урон оружия или часть силы атаки игрока.",
    )
    basic_attack_damage_type = models.CharField(
        max_length=20,
        choices=RpgDamageType.choices,
        default=RpgDamageType.PHYSICAL,
        verbose_name="Тип урона ЛКМ",
    )
    basic_attack_scaling_stat = models.CharField(
        max_length=20,
        choices=RpgScalingStat.choices,
        default=RpgScalingStat.ATTACK_POWER,
        verbose_name="Стат скейла ЛКМ",
    )
    basic_attack_scaling_multiplier = models.FloatField(
        default=0.7,
        verbose_name="Множитель стата ЛКМ",
    )
    basic_attack_cooldown_seconds = models.FloatField(
        default=0.8,
        verbose_name="КД ЛКМ, сек",
    )
    projectile_speed_pixels = models.PositiveIntegerField(
        default=0,
        verbose_name="Скорость снаряда, px/сек",
        help_text="0 = авто. Используется клиентом для визуала выстрела.",
    )
    projectile_size_pixels = models.PositiveIntegerField(
        default=0,
        verbose_name="Размер снаряда, px",
        help_text="0 = авто.",
    )
    weapon_animation_key = models.CharField(
        max_length=80,
        blank=True,
        default="",
        verbose_name="Ключ анимации оружия",
        help_text="Пусто = клиент подберет анимацию по weapon_type с безопасным fallback.",
    )
    is_usable = models.BooleanField(
        default=False,
        verbose_name="Можно использовать",
        help_text="Если включено, предмет можно активировать из инвентаря. Тип предмета не важен.",
    )
    is_stackable = models.BooleanField(default=False, verbose_name="Складывается в стак")
    max_stack = models.PositiveIntegerField(default=1, verbose_name="Макс. стак")

    # Базовые параметры
    base_damage_min = models.PositiveIntegerField(default=0, verbose_name="Мин. урон")
    base_damage_max = models.PositiveIntegerField(default=0, verbose_name="Макс. урон")
    base_armor = models.PositiveIntegerField(default=0, verbose_name="Броня")

    # Требования
    required_level = models.PositiveIntegerField(default=1, verbose_name="Требуемый уровень")
    required_strength = models.PositiveIntegerField(default=0, verbose_name="Требует силы")
    required_agility = models.PositiveIntegerField(default=0, verbose_name="Требует ловкости")
    required_intelligence = models.PositiveIntegerField(default=0, verbose_name="Требует интеллекта")
    required_vitality = models.PositiveIntegerField(default=0, verbose_name="Требует живучести")
    required_wisdom = models.PositiveIntegerField(default=0, verbose_name="Требует мудрости")
    required_luck = models.PositiveIntegerField(default=0, verbose_name="Требует удачи")

    # Бонусы к статам
    bonus_strength = models.IntegerField(default=0, verbose_name="+ Сила")
    bonus_agility = models.IntegerField(default=0, verbose_name="+ Ловкость")
    bonus_intelligence = models.IntegerField(default=0, verbose_name="+ Интеллект")
    bonus_vitality = models.IntegerField(default=0, verbose_name="+ Живучесть")
    bonus_wisdom = models.IntegerField(default=0, verbose_name="+ Мудрость")
    bonus_luck = models.IntegerField(default=0, verbose_name="+ Удача")

    # Бонусы к боевым параметрам
    bonus_max_hp = models.IntegerField(default=0, verbose_name="+ Макс. HP")
    bonus_max_mana = models.IntegerField(default=0, verbose_name="+ Макс. мана")
    bonus_max_stamina = models.IntegerField(default=0, verbose_name="+ Макс. выносливость")
    bonus_attack_power = models.IntegerField(default=0, verbose_name="+ Сила атаки")
    bonus_magic_power = models.IntegerField(default=0, verbose_name="+ Магическая сила")
    bonus_defense = models.IntegerField(default=0, verbose_name="+ Защита")
    bonus_resistance = models.IntegerField(default=0, verbose_name="+ Сопротивление")
    bonus_speed = models.IntegerField(default=0, verbose_name="+ Скорость")
    bonus_crit_chance = models.IntegerField(default=0, verbose_name="+ Крит шанс")
    bonus_dodge_chance = models.IntegerField(default=0, verbose_name="+ Уклонение")

    icon = models.CharField(max_length=80, blank=True, default="", verbose_name="Иконка")
    sprite_key = models.CharField(max_length=80, blank=True, default="", verbose_name="Ключ спрайта")
    price_gold = models.PositiveIntegerField(default=0, verbose_name="Цена в золоте")

    payload_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Доп. данные",
        help_text="Для будущих механик: proc, set_bonus, durability_rules и т.д.",
    )

    is_active = models.BooleanField(default=True, verbose_name="Активен")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_item_template"
        verbose_name = "RPG2: шаблон предмета"
        verbose_name_plural = "RPG2: шаблоны предметов"
        ordering = ["item_type", "rarity", "code"]
        indexes = [
            models.Index(fields=["item_type", "is_active"], name="rpg2_item_type_active_idx"),
            models.Index(fields=["rarity"], name="rpg2_item_rarity_idx"),
            models.Index(fields=["required_level"], name="rpg2_item_req_level_idx"),
        ]

    def __str__(self):
        return f"{self.title} [{self.code}]"

    @property
    def is_ranged_weapon(self):
        payload = self.payload_json if isinstance(self.payload_json, dict) else {}
        return bool(
            self.weapon_type in {RpgWeaponType.BOW, RpgWeaponType.CROSSBOW}
            or payload.get("is_ranged_weapon")
            or payload.get("ranged")
        )

    @property
    def uses_both_hands(self):
        return bool(
            self.is_two_handed
            or self.weapon_type in {
                RpgWeaponType.TWO_HANDED_SWORD,
                RpgWeaponType.BOW,
                RpgWeaponType.CROSSBOW,
            }
        )

    def get_attack_range_pixels(self):
        if self.attack_range_pixels:
            return int(self.attack_range_pixels)

        if self.weapon_type in {RpgWeaponType.BOW, RpgWeaponType.CROSSBOW}:
            return 260

        if self.weapon_type == RpgWeaponType.SPEAR:
            return 82

        if self.uses_both_hands:
            return 70

        return 46

    def get_attack_arc_degrees(self):
        if self.attack_arc_degrees:
            return int(self.attack_arc_degrees)

        if self.weapon_type in {RpgWeaponType.BOW, RpgWeaponType.CROSSBOW}:
            return 8

        if self.weapon_type == RpgWeaponType.SPEAR:
            return 22

        if self.uses_both_hands:
            return 86

        return 72

    def get_attack_shape(self):
        if self.attack_shape:
            return self.attack_shape

        if self.weapon_type in {RpgWeaponType.BOW, RpgWeaponType.CROSSBOW}:
            return RpgAttackShape.PROJECTILE

        if self.weapon_type == RpgWeaponType.SPEAR:
            return RpgAttackShape.LINE

        return RpgAttackShape.ARC

    def get_basic_attack_power(self, character_stats=None):
        if self.basic_attack_power:
            return int(self.basic_attack_power)

        if self.base_damage_min or self.base_damage_max:
            high = self.base_damage_max or self.base_damage_min
            low = self.base_damage_min or high
            return max(1, int(round((low + high) / 2)))

        stats = character_stats or {}
        attack_power = int(stats.get("attack_power") or stats.get("attackPower") or 0)
        return max(1, int(round(attack_power * 0.35))) if attack_power else 1

    def get_attack_radius_pixels(self):
        if self.attack_radius_pixels:
            return int(self.attack_radius_pixels)

        shape = self.get_attack_shape()
        if shape == RpgAttackShape.AREA:
            return 64
        if shape == RpgAttackShape.PROJECTILE:
            return 12
        if shape == RpgAttackShape.LINE:
            return 14
        return 0

    def get_projectile_speed_pixels(self):
        if self.projectile_speed_pixels:
            return int(self.projectile_speed_pixels)
        if self.weapon_type == RpgWeaponType.CROSSBOW:
            return 760
        if self.weapon_type == RpgWeaponType.BOW:
            return 680
        return 0

    def get_projectile_size_pixels(self):
        if self.projectile_size_pixels:
            return int(self.projectile_size_pixels)
        if self.weapon_type == RpgWeaponType.CROSSBOW:
            return 4
        if self.weapon_type == RpgWeaponType.BOW:
            return 5
        return 0

    def get_weapon_animation_key(self):
        if self.weapon_animation_key:
            return self.weapon_animation_key

        mapping = {
            RpgWeaponType.SWORD: "attack_sword",
            RpgWeaponType.ONE_HANDED_SWORD: "attack_sword",
            RpgWeaponType.TWO_HANDED_SWORD: "attack_two_handed_sword",
            RpgWeaponType.AXE: "attack_axe",
            RpgWeaponType.STAFF: "attack_staff",
            RpgWeaponType.WAND: "attack_staff",
            RpgWeaponType.BOW: "attack_bow",
            RpgWeaponType.CROSSBOW: "attack_crossbow",
            RpgWeaponType.SPEAR: "attack_spear",
            RpgWeaponType.MACE: "attack_mace",
            RpgWeaponType.DAGGER: "attack_dagger",
        }
        return mapping.get(self.weapon_type, "attack_unarmed")

    def clean(self):
        super().clean()

        if self.item_type == RpgItemType.WEAPON and not self.weapon_type:
            raise ValidationError({"weapon_type": "Для оружия нужно указать тип оружия."})

        if self.item_type != RpgItemType.WEAPON and self.weapon_type:
            raise ValidationError({"weapon_type": "Тип оружия можно указывать только для оружия."})

        if self.item_type != RpgItemType.WEAPON and self.is_two_handed:
            raise ValidationError({"is_two_handed": "Двуручность можно указывать только для оружия."})

        if self.item_type != RpgItemType.WEAPON and (
            self.attack_range_pixels
            or self.attack_arc_degrees
            or self.attack_shape
            or self.attack_radius_pixels
            or self.basic_attack_power
            or self.basic_attack_damage_type != RpgDamageType.PHYSICAL
            or self.basic_attack_scaling_stat != RpgScalingStat.ATTACK_POWER
            or self.basic_attack_scaling_multiplier != 0.7
            or self.basic_attack_cooldown_seconds != 0.8
            or self.projectile_speed_pixels
            or self.projectile_size_pixels
            or self.weapon_animation_key
        ):
            raise ValidationError("Боевые параметры атаки можно указывать только для оружия.")

        if self.item_type != RpgItemType.ARMOR and self.armor_weight != RpgArmorWeight.NONE:
            raise ValidationError({"armor_weight": "Тип брони можно указывать только для брони."})

        if self.is_stackable and self.max_stack <= 1:
            raise ValidationError({"max_stack": "Для стакуемого предмета max_stack должен быть больше 1."})

        if not self.is_stackable and self.max_stack != 1:
            raise ValidationError({"max_stack": "Для нестакуемого предмета max_stack должен быть 1."})

        if self.base_damage_max and self.base_damage_min > self.base_damage_max:
            raise ValidationError({"base_damage_max": "Макс. урон не может быть меньше мин. урона."})


class RpgItemAllowedSlot(models.Model):
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="allowed_slots",
        verbose_name="Предмет",
    )
    slot_code = models.CharField(
        max_length=30,
        choices=RpgEquipmentSlot.choices,
        verbose_name="Слот",
    )

    class Meta:
        db_table = "rpg2_item_allowed_slot"
        verbose_name = "RPG2: разрешенный слот предмета"
        verbose_name_plural = "RPG2: разрешенные слоты предметов"
        constraints = [
            models.UniqueConstraint(
                fields=["item", "slot_code"],
                name="rpg2_unique_item_allowed_slot",
            )
        ]

    def __str__(self):
        return f"{self.item.code} -> {self.slot_code}"

    def clean(self):
        super().clean()

        if not self.item.is_equippable:
            raise ValidationError("Слоты можно указывать только для экипируемых предметов.")


class RpgItemStatusEffect(models.Model):
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="status_effect_links",
        verbose_name="Предмет",
    )
    effect = models.ForeignKey(
        RpgStatusEffectTemplate,
        on_delete=models.PROTECT,
        related_name="item_links",
        verbose_name="Бафф/дебафф",
    )
    trigger = models.CharField(
        max_length=30,
        choices=RpgItemStatusEffectTrigger.choices,
        default=RpgItemStatusEffectTrigger.ON_USE,
        verbose_name="Когда применять",
    )
    level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Уровень")
    stack_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Стаки")
    proc_chance_percent = models.PositiveIntegerField(
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Шанс срабатывания, %",
    )
    duration_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Длительность override, сек",
        help_text="Пусто = длительность шаблона. 0 = без срока.",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_item_status_effect"
        verbose_name = "RPG2: эффект предмета"
        verbose_name_plural = "RPG2: эффекты предметов"
        ordering = ["item", "trigger", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["item", "effect", "trigger"], name="rpg2_unique_item_status_effect"),
        ]

    def __str__(self):
        return f"{self.item.code}: {self.effect.code} ({self.trigger})"


class RpgItemSkillModifier(models.Model):
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="skill_modifiers",
        verbose_name="Предмет",
    )
    skill = models.ForeignKey(
        RpgSkill,
        on_delete=models.PROTECT,
        related_name="item_modifiers",
        verbose_name="Навык",
    )
    power_delta = models.IntegerField(default=0, verbose_name="+/- сила")
    power_multiplier = models.FloatField(default=1.0, verbose_name="Множитель силы")
    cooldown_seconds_delta = models.FloatField(default=0.0, verbose_name="+/- КД, сек")
    cooldown_multiplier = models.FloatField(default=1.0, verbose_name="Множитель КД")
    resource_cost_delta = models.IntegerField(default=0, verbose_name="+/- стоимость")
    resource_cost_multiplier = models.FloatField(default=1.0, verbose_name="Множитель стоимости")
    range_pixels_delta = models.IntegerField(default=0, verbose_name="+/- дальность, px")
    range_multiplier = models.FloatField(default=1.0, verbose_name="Множитель дальности")
    effect_json_merge = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Доп. JSON в навык",
        help_text="Мержится в effect_json навыка только для этого предмета. status_effects_on_hit добавляются к списку.",
    )
    added_status_effect = models.ForeignKey(
        RpgStatusEffectTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="item_skill_modifiers",
        verbose_name="Добавить эффект",
        help_text="Нельзя выбирать эффект, который выдает навык.",
    )
    level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Уровень эффекта")
    stack_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)], verbose_name="Стаки эффекта")
    proc_chance_percent = models.PositiveIntegerField(
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name="Шанс эффекта, %",
    )
    duration_seconds = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Длительность эффекта override, сек",
        help_text="Пусто = длительность шаблона. 0 = без срока.",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_item_skill_modifier"
        verbose_name = "RPG2: модификатор навыка предметом"
        verbose_name_plural = "RPG2: модификаторы навыков предметами"
        ordering = ["item", "skill", "sort_order", "id"]
        indexes = [
            models.Index(fields=["item", "is_active"], name="rpg2_item_skill_mod_item_idx"),
            models.Index(fields=["skill", "is_active"], name="rpg2_item_skill_mod_skill_idx"),
        ]

    def __str__(self):
        return f"{self.item.code}: {self.skill.code}"

    def clean(self):
        super().clean()

        if self.added_status_effect_id and self.added_status_effect.granted_skill_id:
            raise ValidationError({"added_status_effect": "Модификатор навыка не может добавлять эффект, который сам выдает навык."})


class RpgWeaponSkillSlot(models.Model):
    """
    Слоты навыков оружия.

    Одно оружие может иметь максимум 3 слота:
    1, 2, 3.
    """

    weapon = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="weapon_skill_slots",
        verbose_name="Оружие",
    )
    slot_number = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(3)],
        verbose_name="Номер слота навыка",
    )
    skill = models.ForeignKey(
        RpgSkill,
        on_delete=models.PROTECT,
        related_name="weapon_slots",
        verbose_name="Навык",
    )

    class Meta:
        db_table = "rpg2_weapon_skill_slot"
        verbose_name = "RPG2: навык оружия"
        verbose_name_plural = "RPG2: навыки оружия"
        ordering = ["weapon", "slot_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["weapon", "slot_number"],
                name="rpg2_unique_weapon_skill_slot_number",
            ),
            models.UniqueConstraint(
                fields=["weapon", "skill"],
                name="rpg2_unique_weapon_skill",
            ),
        ]

    def __str__(self):
        return f"{self.weapon.code}: {self.slot_number} -> {self.skill.code}"

    def clean(self):
        super().clean()

        if self.weapon.item_type != RpgItemType.WEAPON:
            raise ValidationError({"weapon": "Навыки можно назначать только оружию."})


class RpgItemSocketTemplate(models.Model):
    """
    Шаблон сокета на шаблоне предмета. При первом обращении к конкретному
    предмету игрока из этих строк создаются RpgInventoryItemSocket.
    """

    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="socket_templates",
        verbose_name="Предмет",
    )
    position = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(8)],
        verbose_name="Позиция сокета",
        help_text="Порядок отображения сокета на предмете. Обычно 1-5.",
    )
    socket_color = models.CharField(
        max_length=20,
        choices=RpgSocketColor.choices,
        default=RpgSocketColor.RED,
        verbose_name="Цвет сокета",
    )
    socket_level = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        verbose_name="Уровень сокета",
    )
    is_unlocked_by_default = models.BooleanField(default=True, verbose_name="Открыт сразу")
    required_character_level = models.PositiveIntegerField(default=1, verbose_name="Уровень для открытия")
    unlock_item_code = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="Код предмета для открытия",
        help_text="Опционально. Расход предмета можно подключить в socket_services.py.",
    )
    unlock_cost_gold = models.PositiveIntegerField(default=0, verbose_name="Стоимость открытия, золото")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. правила")

    class Meta:
        db_table = "rpg2_item_socket_template"
        verbose_name = "RPG2: шаблон сокета предмета"
        verbose_name_plural = "RPG2: шаблоны сокетов предметов"
        ordering = ["item", "position"]
        constraints = [
            models.UniqueConstraint(fields=["item", "position"], name="rpg2_unique_socket_template_pos"),
        ]
        indexes = [
            models.Index(fields=["item", "position"], name="rpg2_socket_tpl_item_pos_idx"),
        ]

    def __str__(self):
        return f"{self.item.code}: {self.position} {self.socket_color} {self.socket_level}"

    def clean(self):
        super().clean()
        if not self.item.is_equippable:
            raise ValidationError({"item": "Сокеты можно задавать только экипируемым предметам."})


class RpgSocketGemTemplate(models.Model):
    """
    Настройки предмета-камня/кристалла/руны. Сам предмет всё ещё хранится как
    RpgItemTemplate, чтобы выпадать с мобов, лежать в инвентаре, продаваться и т.д.
    """

    item = models.OneToOneField(
        RpgItemTemplate,
        on_delete=models.CASCADE,
        related_name="socket_gem_template",
        verbose_name="Предмет-камень",
    )
    gem_type = models.CharField(
        max_length=20,
        choices=RpgSocketGemType.choices,
        default=RpgSocketGemType.STONE,
        verbose_name="Тип усилителя",
    )
    socket_color = models.CharField(
        max_length=20,
        choices=RpgSocketColor.choices,
        default=RpgSocketColor.RED,
        verbose_name="Основной цвет",
    )
    allowed_socket_colors = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Разрешённые цвета сокетов",
        help_text="Пусто = только основной цвет. Пример: ['red', 'blue'].",
    )
    required_socket_level = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        verbose_name="Требуемый уровень сокета",
    )
    required_character_level = models.PositiveIntegerField(default=1, verbose_name="Требуемый уровень персонажа")
    max_upgrade_level = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(20)], verbose_name="Макс. улучшение")
    is_unique = models.BooleanField(default=False, verbose_name="Уникальный")
    conflict_group = models.CharField(
        max_length=80,
        blank=True,
        default="",
        verbose_name="Группа конфликта",
        help_text="В один предмет нельзя вставить два камня из одной conflict_group.",
    )
    set_code = models.CharField(max_length=80, blank=True, default="", verbose_name="Код набора")
    allowed_item_types = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Типы предметов",
        help_text="Пусто = любые экипируемые. Пример: ['weapon', 'armor'].",
    )
    allowed_weapon_types = models.JSONField(
        default=list,
        blank=True,
        verbose_name="Типы оружия",
        help_text="Пусто = любое оружие. Пример: ['sword', 'dagger'].",
    )
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. правила")
    is_active = models.BooleanField(default=True, verbose_name="Активен")

    class Meta:
        db_table = "rpg2_socket_gem_template"
        verbose_name = "RPG2: камень/кристалл для сокета"
        verbose_name_plural = "RPG2: камни/кристаллы для сокетов"
        ordering = ["socket_color", "required_socket_level", "item__rarity", "item__code"]
        indexes = [
            models.Index(fields=["socket_color", "is_active"], name="rpg2_gem_color_active_idx"),
            models.Index(fields=["set_code"], name="rpg2_gem_set_idx"),
            models.Index(fields=["conflict_group"], name="rpg2_gem_conflict_idx"),
        ]

    def __str__(self):
        return f"{self.item.title} [{self.gem_type}/{self.socket_color}]"

    def get_allowed_socket_colors(self):
        colors = self.allowed_socket_colors if isinstance(self.allowed_socket_colors, list) else []
        result = [str(color).strip().lower() for color in colors if str(color).strip()]
        return result or [self.socket_color]

    def clean(self):
        super().clean()
        if self.item.is_stackable:
            raise ValidationError({"item": "Камни для сокетов должны быть нестакуемыми, чтобы хранить улучшение и привязку."})
        if self.item.item_type not in {RpgItemType.GEM, RpgItemType.MATERIAL, RpgItemType.OTHER}:
            raise ValidationError({"item": "Для камня лучше использовать тип item_type='gem'. Допустимы также material/other для старых предметов."})


class RpgSocketGemBonus(models.Model):
    gem = models.ForeignKey(
        RpgSocketGemTemplate,
        on_delete=models.CASCADE,
        related_name="bonuses",
        verbose_name="Камень",
    )
    stat_key = models.CharField(
        max_length=50,
        choices=RpgSocketBonusStat.choices,
        verbose_name="Характеристика",
    )
    value = models.IntegerField(default=0, verbose_name="Значение")
    value_type = models.CharField(
        max_length=20,
        choices=RpgSocketBonusValueType.choices,
        default=RpgSocketBonusValueType.FLAT,
        verbose_name="Тип значения",
    )
    per_upgrade_value = models.IntegerField(default=0, verbose_name="+ за уровень улучшения")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_socket_gem_bonus"
        verbose_name = "RPG2: бонус камня"
        verbose_name_plural = "RPG2: бонусы камней"
        ordering = ["gem", "sort_order", "id"]
        indexes = [
            models.Index(fields=["gem", "is_active"], name="rpg2_gem_bonus_active_idx"),
        ]

    def __str__(self):
        suffix = "%" if self.value_type == RpgSocketBonusValueType.PERCENT else ""
        return f"{self.gem.item.code}: {self.stat_key} {self.value}{suffix}"

    def build_value(self, upgrade_level=0):
        try:
            upgrade_level = max(0, int(upgrade_level or 0))
        except (TypeError, ValueError):
            upgrade_level = 0
        return int(self.value or 0) + int(self.per_upgrade_value or 0) * upgrade_level


class RpgSocketSetBonus(models.Model):
    set_code = models.CharField(max_length=80, db_index=True, verbose_name="Код набора")
    title = models.CharField(max_length=140, blank=True, default="", verbose_name="Название")
    required_count = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(2), MaxValueValidator(12)], verbose_name="Нужно камней")
    stat_key = models.CharField(max_length=50, choices=RpgSocketBonusStat.choices, verbose_name="Характеристика")
    value = models.IntegerField(default=0, verbose_name="Значение")
    value_type = models.CharField(max_length=20, choices=RpgSocketBonusValueType.choices, default=RpgSocketBonusValueType.FLAT, verbose_name="Тип значения")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_socket_set_bonus"
        verbose_name = "RPG2: бонус набора камней"
        verbose_name_plural = "RPG2: бонусы наборов камней"
        ordering = ["set_code", "required_count", "sort_order", "id"]
        indexes = [
            models.Index(fields=["set_code", "required_count", "is_active"], name="rpg2_set_bonus_lookup_idx"),
        ]

    def __str__(self):
        return f"{self.set_code} x{self.required_count}: {self.stat_key} {self.value}"


class RpgInventoryItemSocket(models.Model):
    """Конкретный сокет конкретного предмета игрока."""

    inventory_item = models.ForeignKey(
        "rpg.RpgInventoryItem",
        on_delete=models.CASCADE,
        related_name="sockets",
        verbose_name="Предмет игрока",
    )
    template = models.ForeignKey(
        RpgItemSocketTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventory_sockets",
        verbose_name="Шаблон сокета",
    )
    position = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(8)], verbose_name="Позиция")
    socket_color = models.CharField(max_length=20, choices=RpgSocketColor.choices, verbose_name="Цвет")
    socket_level = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(10)], verbose_name="Уровень")
    is_unlocked = models.BooleanField(default=True, verbose_name="Открыт")
    inserted_gem_inventory_item = models.ForeignKey(
        "rpg.RpgInventoryItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inserted_into_sockets",
        verbose_name="Вставленный камень",
    )
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. данные")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_inventory_item_socket"
        verbose_name = "RPG2: сокет предмета игрока"
        verbose_name_plural = "RPG2: сокеты предметов игроков"
        ordering = ["inventory_item", "position"]
        constraints = [
            models.UniqueConstraint(fields=["inventory_item", "position"], name="rpg2_unique_inventory_socket_pos"),
            models.UniqueConstraint(
                fields=["inserted_gem_inventory_item"],
                condition=models.Q(inserted_gem_inventory_item__isnull=False),
                name="rpg2_unique_inserted_gem_item",
            ),
        ]
        indexes = [
            models.Index(fields=["inventory_item", "position"], name="rpg2_inv_socket_item_pos_idx"),
            models.Index(fields=["inserted_gem_inventory_item"], name="rpg2_inv_socket_gem_idx"),
        ]

    def __str__(self):
        gem = self.inserted_gem_inventory_item.item.code if self.inserted_gem_inventory_item_id else "empty"
        return f"{self.inventory_item_id}: socket {self.position} {self.socket_color}/{self.socket_level} -> {gem}"

    def clean(self):
        super().clean()
        if self.inventory_item_id and not self.inventory_item.item.is_equippable:
            raise ValidationError({"inventory_item": "Сокеты могут быть только у экипируемых предметов."})
        if self.inserted_gem_inventory_item_id:
            if self.inserted_gem_inventory_item.character_id != self.inventory_item.character_id:
                raise ValidationError({"inserted_gem_inventory_item": "Камень принадлежит другому персонажу."})
            if not hasattr(self.inserted_gem_inventory_item.item, "socket_gem_template"):
                raise ValidationError({"inserted_gem_inventory_item": "У предмета нет настроек камня для сокета."})


class RpgInventoryItem(models.Model):
    character = models.ForeignKey(
        RpgCharacter,
        on_delete=models.CASCADE,
        related_name="rpg2_inventory",
        verbose_name="Персонаж",
    )
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.PROTECT,
        related_name="rpg2_inventory_items",
        verbose_name="Предмет",
    )

    quantity = models.PositiveIntegerField(default=1, verbose_name="Количество")
    slot_index = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(29)],
        verbose_name="Слот инвентаря",
        help_text="0-индексированный слот в клиентском инвентаре. Null нужен для старых/удаленных записей.",
    )
    status = models.CharField(
        max_length=20,
        choices=RpgInventoryItemStatus.choices,
        default=RpgInventoryItemStatus.ACTIVE,
        verbose_name="Статус",
    )

    durability_current = models.PositiveIntegerField(default=100, verbose_name="Текущая прочность")
    durability_max = models.PositiveIntegerField(default=100, verbose_name="Макс. прочность")

    bound_to_character = models.BooleanField(default=False, verbose_name="Привязан к персонажу")
    item_payload_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Индивидуальные данные предмета",
        help_text="Например: заточка, случайные бонусы, уникальный ролл.",
    )

    acquired_at = models.DateTimeField(auto_now_add=True, verbose_name="Получен")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_inventory_item"
        verbose_name = "RPG2: предмет в инвентаре"
        verbose_name_plural = "RPG2: предметы в инвентаре"
        ordering = ["-acquired_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "slot_index"],
                condition=models.Q(
                    slot_index__isnull=False,
                    status__in=[
                        RpgInventoryItemStatus.ACTIVE,
                        RpgInventoryItemStatus.EQUIPPED,
                    ],
                ),
                name="rpg2_unique_inventory_slot_per_character",
            )
        ]
        indexes = [
            models.Index(fields=["character", "status"], name="rpg2_inv_char_status_idx"),
            models.Index(fields=["item", "status"], name="rpg2_inv_item_status_idx"),
            models.Index(fields=["character", "slot_index"], name="rpg2_inv_char_slot_idx"),
        ]

    def __str__(self):
        return f"{self.character.name}: {self.item.title} x{self.quantity}"

    def clean(self):
        super().clean()

        if self.item.is_stackable:
            if self.quantity > self.item.max_stack:
                raise ValidationError({"quantity": f"Максимальный стак: {self.item.max_stack}."})
        else:
            if self.quantity != 1:
                raise ValidationError({"quantity": "У нестакуемого предмета количество должно быть 1."})

        if self.durability_current > self.durability_max:
            raise ValidationError({"durability_current": "Текущая прочность не может быть больше максимальной."})


class RpgEquippedItem(models.Model):
    character = models.ForeignKey(
        RpgCharacter,
        on_delete=models.CASCADE,
        related_name="rpg2_equipped_items",
        verbose_name="Персонаж",
    )
    slot_code = models.CharField(
        max_length=30,
        choices=RpgEquipmentSlot.choices,
        verbose_name="Слот",
    )
    inventory_item = models.ForeignKey(
        RpgInventoryItem,
        on_delete=models.CASCADE,
        related_name="equipped_slots",
        verbose_name="Предмет из инвентаря",
    )

    equipped_at = models.DateTimeField(auto_now_add=True, verbose_name="Надето")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")

    class Meta:
        db_table = "rpg2_equipped_item"
        verbose_name = "RPG2: надетый предмет"
        verbose_name_plural = "RPG2: надетые предметы"
        ordering = ["character", "slot_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "slot_code"],
                name="rpg2_unique_equipped_slot_per_character",
            ),
            models.UniqueConstraint(
                fields=["inventory_item"],
                name="rpg2_unique_equipped_inventory_item",
            ),
        ]
        indexes = [
            models.Index(fields=["character", "slot_code"], name="rpg2_eq_char_slot_idx"),
        ]

    def __str__(self):
        return f"{self.character.name}: {self.slot_code} -> {self.inventory_item.item.title}"

    def clean(self):
        super().clean()

        if self.inventory_item.character_id != self.character_id:
            raise ValidationError("Нельзя надеть предмет другого персонажа.")

        item = self.inventory_item.item

        if not item.is_equippable:
            raise ValidationError("Этот предмет нельзя надеть.")

        if self.inventory_item.status not in [
            RpgInventoryItemStatus.ACTIVE,
            RpgInventoryItemStatus.EQUIPPED,
        ]:
            raise ValidationError("Предмет должен быть активен или уже надет.")

        if not item.allowed_slots.filter(slot_code=self.slot_code).exists():
            raise ValidationError({"slot_code": "Этот предмет нельзя надеть в выбранный слот."})

        if item.weapon_type == RpgWeaponType.SHIELD and self.slot_code != RpgEquipmentSlot.OFF_HAND:
            raise ValidationError({"slot_code": "Щит можно экипировать только во вторую руку."})

        hand_slots = {RpgEquipmentSlot.MAIN_HAND, RpgEquipmentSlot.OFF_HAND}
        if self.slot_code in hand_slots:
            equipped_hands = (
                RpgEquippedItem.objects
                .filter(character=self.character, slot_code__in=hand_slots)
                .exclude(inventory_item=self.inventory_item)
                .select_related("inventory_item__item")
            )

            if item.uses_both_hands:
                if self.slot_code != RpgEquipmentSlot.MAIN_HAND:
                    raise ValidationError({"slot_code": "Этот предмет занимает обе руки."})

                if equipped_hands.exists():
                    raise ValidationError("Нельзя экипировать двуручное оружие, пока в руках уже есть другой предмет.")
            else:
                if self.slot_code == RpgEquipmentSlot.OFF_HAND:
                    main_hand = next(
                        (
                            equipped
                            for equipped in equipped_hands
                            if equipped.slot_code == RpgEquipmentSlot.MAIN_HAND
                        ),
                        None,
                    )
                    if main_hand and main_hand.inventory_item.item.uses_both_hands:
                        if item.weapon_type == RpgWeaponType.SHIELD:
                            raise ValidationError("Нельзя экипировать щит вместе с двуручным оружием.")
                        raise ValidationError("Нельзя экипировать предмет во вторую руку вместе с двуручным оружием.")

        stats = self.character.build_total_stats()

        if self.character.level < item.required_level:
            raise ValidationError("Недостаточный уровень персонажа.")

        requirements = {
            "strength": item.required_strength,
            "agility": item.required_agility,
            "intelligence": item.required_intelligence,
            "vitality": item.required_vitality,
            "wisdom": item.required_wisdom,
            "luck": item.required_luck,
        }

        for stat_code, required_value in requirements.items():
            if required_value and stats.get(stat_code, 0) < required_value:
                raise ValidationError(f"Недостаточно характеристики: {stat_code}.")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

        if self.inventory_item.status != RpgInventoryItemStatus.EQUIPPED:
            self.inventory_item.status = RpgInventoryItemStatus.EQUIPPED
            self.inventory_item.save(update_fields=["status", "updated_at"])

    def delete(self, *args, **kwargs):
        inventory_item = self.inventory_item
        super().delete(*args, **kwargs)

        if not inventory_item.equipped_slots.exists():
            inventory_item.status = RpgInventoryItemStatus.ACTIVE
            inventory_item.save(update_fields=["status", "updated_at"])


class RpgInventoryTransaction(models.Model):
    character = models.ForeignKey(
        RpgCharacter,
        on_delete=models.CASCADE,
        related_name="rpg2_inventory_transactions",
        verbose_name="Персонаж",
    )
    inventory_item = models.ForeignKey(
        RpgInventoryItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="Предмет инвентаря",
    )
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.PROTECT,
        related_name="rpg2_transactions",
        verbose_name="Шаблон предмета",
    )

    transaction_type = models.CharField(
        max_length=30,
        choices=RpgInventoryTransactionType.choices,
        verbose_name="Тип операции",
    )
    quantity = models.IntegerField(default=1, verbose_name="Количество")
    description = models.CharField(max_length=255, blank=True, default="", verbose_name="Описание")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. данные")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")

    class Meta:
        db_table = "rpg2_inventory_transaction"
        verbose_name = "RPG2: транзакция инвентаря"
        verbose_name_plural = "RPG2: транзакции инвентаря"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["character", "created_at"], name="rpg2_inv_tx_char_date_idx"),
            models.Index(fields=["transaction_type"], name="rpg2_inv_tx_type_idx"),
        ]

    def __str__(self):
        return f"{self.character.name}: {self.transaction_type} {self.item.code} x{self.quantity}"


class RpgWorldDrop(models.Model):
    """
    Физический предмет, лежащий на карте.

    Важно:
    - это НЕ предмет в инвентаре игрока;
    - при выбрасывании из инвентаря создается запись здесь;
    - при поднятии запись помечается is_picked=True, а предмет добавляется в инвентарь.
    """

    map_id = models.CharField(
        max_length=100,
        default="default",
        db_index=True,
        verbose_name="ID карты",
    )
    item = models.ForeignKey(
        RpgItemTemplate,
        on_delete=models.PROTECT,
        related_name="rpg2_world_drops",
        verbose_name="Предмет",
    )
    quantity = models.PositiveIntegerField(default=1, verbose_name="Количество")

    x = models.FloatField(default=0, verbose_name="X")
    y = models.FloatField(default=0, verbose_name="Y")

    dropped_by_character = models.ForeignKey(
        RpgCharacter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rpg2_created_world_drops",
        verbose_name="Кто выбросил",
    )
    picked_by_character = models.ForeignKey(
        RpgCharacter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rpg2_picked_world_drops",
        verbose_name="Кто поднял",
    )

    is_picked = models.BooleanField(default=False, verbose_name="Поднят")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. данные")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    picked_at = models.DateTimeField(null=True, blank=True, verbose_name="Поднят в")
    expires_at = models.DateTimeField(null=True, blank=True, verbose_name="Исчезнет в")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_world_drop"
        verbose_name = "RPG2: дроп на карте"
        verbose_name_plural = "RPG2: дроп на карте"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["map_id", "is_picked"], name="rpg2_drop_map_picked_idx"),
            models.Index(fields=["created_at"], name="rpg2_drop_created_idx"),
            models.Index(fields=["item", "is_picked"], name="rpg2_drop_item_picked_idx"),
        ]

    def __str__(self):
        return f"{self.map_id}: {self.item.title} x{self.quantity} ({self.x:.0f}, {self.y:.0f})"

    def clean(self):
        super().clean()

        if self.quantity <= 0:
            raise ValidationError({"quantity": "Количество должно быть больше 0."})

        if self.item_id and not self.item.is_stackable and self.quantity != 1:
            raise ValidationError({"quantity": "У нестакуемого предмета количество должно быть 1."})

from .combat_models import *  # noqa: F401,F403

from .resource_models import (
    RpgResourceTemplate,
    RpgResourceDrop,
    RpgResourceSpawnPoint,
    RpgResourceWorldInstance,
    RpgGatherResultLog,
)

from .npc_models import *  # noqa: F401,F403
from .quest_models import *  # noqa: F401,F403
from .crafting_models import *  # noqa: F401,F403
from .trade_models import *  # noqa: F401,F403
from .pvp_models import *  # noqa: F401,F403

# RPG World Events v2 models
from .world_events.models import (
    RpgWorldEventTemplate,
    RpgWorldEventSchedule,
    RpgWorldEventCondition,
    RpgWorldEventEffect,
    RpgWorldEventNotification,
    RpgWorldEventOccurrence,
)

# RPG2 party system models. Keep these imports at the end so Django discovers
# models stored in party_models.py without creating circular imports.
from .party_models import RpgParty, RpgPartyMember, RpgPartyInvite, RpgPartyRewardLog  # noqa: E402,F401



from .rift_models import (  # noqa: E402,F401
    RpgRiftTemplate,
    RpgRiftSpawnZone,
    RpgRiftSpawnPoint,
    RpgRiftRoomTemplate,
    RpgWorldRift,
    RpgRiftRun,
    RpgRiftRunPlayer,
    RpgRiftRunRoom,
    RpgRiftRewardItem,
)


from .knowledge.models import RpgKnowledgeVisualSubmission  # noqa: E402,F401
