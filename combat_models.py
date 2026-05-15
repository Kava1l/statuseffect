from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


class RpgMobRank(models.TextChoices):
    NORMAL = "normal", "Обычный"
    ELITE = "elite", "Элитный"
    BOSS = "boss", "Босс"
    WORLD_BOSS = "world_boss", "Мировой босс"


class RpgMobBehavior(models.TextChoices):
    PASSIVE = "passive", "Пассивный"
    AGGRESSIVE = "aggressive", "Агрессивный"
    DEFENSIVE = "defensive", "Защитный"
    CASTER = "caster", "Кастер"
    RANGED = "ranged", "Дальний бой"
    SUPPORT = "support", "Поддержка"


class RpgMobInstanceStatus(models.TextChoices):
    ALIVE = "alive", "Жив"
    IN_COMBAT = "in_combat", "В бою"
    DEAD = "dead", "Мертв"
    DESPAWNED = "despawned", "Убран"


class RpgPveBattleStatus(models.TextChoices):
    CREATED = "created", "Создан"
    ACTIVE = "active", "Активен"
    WON = "won", "Победа"
    LOST = "lost", "Поражение"
    FLED = "fled", "Побег"
    EXPIRED = "expired", "Истек"
    ERROR = "error", "Ошибка"


class RpgPveFinishReason(models.TextChoices):
    MOB_DEFEATED = "mob_defeated", "Моб побежден"
    PLAYER_DEFEATED = "player_defeated", "Игрок побежден"
    PLAYER_FLED = "player_fled", "Игрок сбежал"
    TIMEOUT = "timeout", "Таймаут"
    SERVER_ERROR = "server_error", "Ошибка сервера"


class RpgMobStatusEffectTrigger(models.TextChoices):
    ON_SPAWN = "on_spawn", "При появлении моба"
    ON_BASIC_ATTACK = "on_basic_attack", "При обычной атаке"


class RpgMobTemplate(models.Model):
    """
    Шаблон моба для новой RPG2/PvE системы.

    Это контентная сущность Django Admin: баланс, внешний вид, базовые статы,
    награды и поведение. Живое состояние боя хранится в Nakama match state.
    """

    code = models.CharField(max_length=100, unique=True, verbose_name="Код моба")
    title = models.CharField(max_length=140, verbose_name="Название")
    subtitle = models.CharField(max_length=180, blank=True, default="", verbose_name="Подпись")
    description = models.TextField(blank=True, default="", verbose_name="Описание")

    rank = models.CharField(
        max_length=20,
        choices=RpgMobRank.choices,
        default=RpgMobRank.NORMAL,
        verbose_name="Ранг",
    )
    behavior = models.CharField(
        max_length=20,
        choices=RpgMobBehavior.choices,
        default=RpgMobBehavior.AGGRESSIVE,
        verbose_name="Поведение",
    )
    damage_type = models.CharField(
        max_length=20,
        default="physical",
        verbose_name="Основной тип урона",
        help_text="Должен совпадать с кодами RpgDamageType: physical/fire/ice/...",
    )

    base_level = models.PositiveIntegerField(default=1, verbose_name="Базовый уровень")
    level_scale_percent = models.PositiveIntegerField(
        default=100,
        verbose_name="Скейл уровня, %",
        help_text="100 = уровень моба примерно равен уровню игрока при автоскейле.",
    )

    base_hp = models.PositiveIntegerField(default=60, verbose_name="HP")
    base_mana = models.PositiveIntegerField(default=0, verbose_name="Мана")
    base_stamina = models.PositiveIntegerField(default=30, verbose_name="Выносливость")
    base_attack_power = models.PositiveIntegerField(default=10, verbose_name="Сила атаки")
    base_magic_power = models.PositiveIntegerField(default=0, verbose_name="Магическая сила")
    base_defense = models.PositiveIntegerField(default=4, verbose_name="Защита")
    base_resistance = models.PositiveIntegerField(default=2, verbose_name="Сопротивление")
    base_speed = models.PositiveIntegerField(default=8, verbose_name="Скорость")
    base_crit_chance = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)], verbose_name="Крит, %")
    base_dodge_chance = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)], verbose_name="Уклонение, %")

    # Множители относительно уровня игрока / стата игрока. Нужны, чтобы моб был пригоден
    # не только для теста, но и для будущих зон с автоскейлом.
    hp_scale_percent = models.PositiveIntegerField(default=100, verbose_name="Скейл HP, %")
    attack_scale_percent = models.PositiveIntegerField(default=100, verbose_name="Скейл атаки, %")
    defense_scale_percent = models.PositiveIntegerField(default=100, verbose_name="Скейл защиты, %")

    aggro_range_pixels = models.PositiveIntegerField(default=180, verbose_name="Радиус агра, px")
    leash_range_pixels = models.PositiveIntegerField(default=420, verbose_name="Радиус возврата, px")
    attack_range_pixels = models.PositiveIntegerField(default=48, verbose_name="Дальность атаки, px")
    action_cooldown_seconds = models.FloatField(default=1.8, verbose_name="Кулдаун действия, сек")

    xp_reward = models.PositiveIntegerField(default=10, verbose_name="XP за победу")
    gold_reward_min = models.PositiveIntegerField(default=0, verbose_name="Мин. золото")
    gold_reward_max = models.PositiveIntegerField(default=0, verbose_name="Макс. золото")

    carcass_resource = models.ForeignKey(
        "rpg.RpgResourceTemplate",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mob_carcass_sources",
        limit_choices_to={"resource_type": "CARCASS"},
        verbose_name="Туша после смерти",
        help_text="Ресурс с типом 'Туша', который появится после смерти моба.",
    )

    carcass_chance_percent = models.PositiveIntegerField(
        default=0,
        validators=[MaxValueValidator(100)],
        verbose_name="Шанс появления туши, %",
        help_text="0 = туша не появляется. 100 = появляется всегда.",
    )

    carcass_offset_radius_pixels = models.PositiveIntegerField(
        default=16,
        verbose_name="Разброс туши от места смерти, px",
        help_text="0 = точно в месте смерти моба.",
    )

    icon = models.CharField(max_length=80, blank=True, default="fa-skull", verbose_name="Иконка")
    sprite_key = models.CharField(max_length=100, blank=True, default="", verbose_name="Ключ спрайта")
    image = models.ImageField(upload_to="rpg/mobs/", blank=True, null=True, verbose_name="Картинка моба")

    animations_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Анимации",
        help_text=(
            "JSON анимаций моба. Поддерживает atlas-кадры и отдельные картинки. "
            "Пример: {'idle_down': {'type': 'atlas', 'frames': ['wolf_idle_0.png']}, "
            "'walk_down': {'type': 'images', 'frames': [{'key': 'wolf_walk_0', 'url': '/static/.../wolf_walk_0.png'}]}}"
        ),
    )

    payload_json = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Доп. данные",
        help_text="AI/паттерны/резисты/фракция/звук/анимации — всё, что понадобится позже.",
    )

    is_active = models.BooleanField(default=True, verbose_name="Активен")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_mob_template"
        verbose_name = "RPG2: моб"
        verbose_name_plural = "RPG2: мобы"
        ordering = ["rank", "base_level", "code"]
        indexes = [
            models.Index(fields=["is_active", "rank"], name="rpg2_mob_active_rank_idx"),
            models.Index(fields=["base_level"], name="rpg2_mob_level_idx"),
        ]

    def __str__(self):
        return f"{self.title} [{self.code}]"

    def clean(self):
        super().clean()

        if self.gold_reward_max and self.gold_reward_max < self.gold_reward_min:
            raise ValidationError({"gold_reward_max": "Максимум золота не может быть меньше минимума."})

        if self.carcass_chance_percent > 0 and not self.carcass_resource_id:
            raise ValidationError({
                "carcass_resource": "Если шанс туши больше 0, нужно выбрать ресурс-тушу."
            })

        if (
            self.carcass_resource_id
            and self.carcass_resource.resource_type != "CARCASS"
        ):
            raise ValidationError({
                "carcass_resource": "Можно выбрать только ресурс с типом 'Туша'."
            })

    def build_scaled_snapshot(self, *, player_stats=None, level_override=None):
        player_stats = player_stats or {}
        player_level = int(player_stats.get("level") or 1)
        level = int(level_override or max(self.base_level, player_level * max(self.level_scale_percent, 1) / 100))
        level = max(level, 1)

        # Мягкий скейл: базовые значения + часть силы игрока, если она передана.
        player_max_hp = int(player_stats.get("max_hp") or 0)
        player_attack = int(player_stats.get("attack_power") or 0)
        player_defense = int(player_stats.get("defense") or 0)

        hp = self.base_hp + max(0, level - self.base_level) * 8
        attack = self.base_attack_power + max(0, level - self.base_level) * 2
        defense = self.base_defense + max(0, level - self.base_level)

        if player_max_hp:
            hp = max(hp, int(player_max_hp * max(self.hp_scale_percent, 1) / 100))
        if player_attack:
            attack = max(attack, int(player_attack * max(self.attack_scale_percent, 1) / 100))
        if player_defense:
            defense = max(defense, int(player_defense * max(self.defense_scale_percent, 1) / 100))

        return {
            "id": self.id,
            "code": self.code,
            "title": self.title,
            "rank": self.rank,
            "behavior": self.behavior,
            "damage_type": self.damage_type,
            "level": level,
            "max_hp": max(hp, 1),
            "current_hp": max(hp, 1),
            "max_mana": self.base_mana,
            "current_mana": self.base_mana,
            "max_stamina": self.base_stamina,
            "current_stamina": self.base_stamina,
            "attack_power": max(attack, 1),
            "magic_power": self.base_magic_power,
            "defense": max(defense, 0),
            "resistance": self.base_resistance,
            "speed": self.base_speed,
            "crit_chance": self.base_crit_chance,
            "dodge_chance": self.base_dodge_chance,
            "attack_range_pixels": self.attack_range_pixels,
            "action_cooldown_seconds": self.action_cooldown_seconds,
            "xp_reward": self.xp_reward,
            "gold_reward_min": self.gold_reward_min,
            "gold_reward_max": self.gold_reward_max,
            "icon": self.icon,
            "sprite_key": self.sprite_key,
            "animations_json": self.animations_json or {},
            "payload_json": self.payload_json or {},
            "payloadJson": self.payload_json or {},
        }


class RpgMobSkillSlot(models.Model):
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.CASCADE,
        related_name="skill_slots",
        verbose_name="Моб",
    )
    slot_number = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(6)],
        verbose_name="Номер слота",
    )
    skill = models.ForeignKey(
        "rpg.RpgSkill",
        on_delete=models.PROTECT,
        related_name="mob_skill_slots",
        verbose_name="Навык",
    )
    weight = models.PositiveIntegerField(default=100, verbose_name="Вес выбора")
    min_hp_percent = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)], verbose_name="Мин. HP моба, %")
    max_hp_percent = models.PositiveIntegerField(default=100, validators=[MaxValueValidator(100)], verbose_name="Макс. HP моба, %")
    cooldown_override_seconds = models.FloatField(null=True, blank=True, verbose_name="Кулдаун override")
    resource_cost_override = models.PositiveIntegerField(null=True, blank=True, verbose_name="Стоимость override")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. правила")
    is_active = models.BooleanField(default=True, verbose_name="Активен")

    class Meta:
        db_table = "rpg2_mob_skill_slot"
        verbose_name = "RPG2: навык моба"
        verbose_name_plural = "RPG2: навыки мобов"
        ordering = ["mob", "slot_number"]
        constraints = [
            models.UniqueConstraint(fields=["mob", "slot_number"], name="rpg2_unique_mob_skill_slot"),
            models.UniqueConstraint(fields=["mob", "skill"], name="rpg2_unique_mob_skill"),
        ]

    def __str__(self):
        return f"{self.mob.code}: {self.slot_number} -> {self.skill.code}"

    def clean(self):
        super().clean()
        if self.max_hp_percent < self.min_hp_percent:
            raise ValidationError({"max_hp_percent": "Макс. HP% не может быть меньше мин. HP%."})


class RpgMobStatusEffect(models.Model):
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.CASCADE,
        related_name="status_effect_links",
        verbose_name="Моб",
    )
    effect = models.ForeignKey(
        "rpg.RpgStatusEffectTemplate",
        on_delete=models.PROTECT,
        related_name="mob_links",
        verbose_name="Бафф/дебафф",
    )
    trigger = models.CharField(
        max_length=30,
        choices=RpgMobStatusEffectTrigger.choices,
        default=RpgMobStatusEffectTrigger.ON_SPAWN,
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
        db_table = "rpg2_mob_status_effect"
        verbose_name = "RPG2: эффект моба"
        verbose_name_plural = "RPG2: эффекты мобов"
        ordering = ["mob", "trigger", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["mob", "effect", "trigger"], name="rpg2_unique_mob_status_effect"),
        ]

    def __str__(self):
        return f"{self.mob.code}: {self.effect.code} ({self.trigger})"


class RpgMobSpawnPoint(models.Model):
    """Точка появления моба на карте. Nakama может использовать это как источник боя."""

    code = models.CharField(max_length=120, unique=True, verbose_name="Код спавна")
    map_id = models.CharField(max_length=100, db_index=True, verbose_name="ID карты")
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.PROTECT,
        related_name="spawn_points",
        verbose_name="Моб",
    )
    x = models.FloatField(default=0, verbose_name="X")
    y = models.FloatField(default=0, verbose_name="Y")
    spawn_radius_pixels = models.PositiveIntegerField(default=0, verbose_name="Радиус спавна, px")
    level_override = models.PositiveIntegerField(null=True, blank=True, verbose_name="Уровень override")
    max_alive = models.PositiveIntegerField(default=1, verbose_name="Макс. живых")
    respawn_seconds = models.PositiveIntegerField(default=30, verbose_name="Респавн, сек")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Доп. данные")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_mob_spawn_point"
        verbose_name = "RPG2: спавн моба"
        verbose_name_plural = "RPG2: спавны мобов"
        ordering = ["map_id", "code"]
        indexes = [
            models.Index(fields=["map_id", "is_active"], name="rpg2_spawn_map_active_idx"),
            models.Index(fields=["mob", "is_active"], name="rpg2_spawn_mob_active_idx"),
        ]

    def __str__(self):
        return f"{self.map_id}: {self.mob.title} [{self.code}]"


class RpgMobWorldInstance(models.Model):
    """
    Зарезервированная живая копия моба для будущего open-world realtime.

    Для первого PvE-теста Nakama может стартовать бой прямо из spawn point.
    Когда перейдешь к постоянным картам, эта модель позволит хранить живых мобов.
    """

    instance_key = models.CharField(max_length=160, unique=True, verbose_name="Ключ инстанса")
    spawn_point = models.ForeignKey(
        "rpg.RpgMobSpawnPoint",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="world_instances",
        verbose_name="Спавн",
    )
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.PROTECT,
        related_name="world_instances",
        verbose_name="Моб",
    )
    map_id = models.CharField(max_length=100, db_index=True, verbose_name="ID карты")
    nakama_match_id = models.CharField(max_length=160, blank=True, default="", db_index=True, verbose_name="Nakama match id")
    status = models.CharField(
        max_length=20,
        choices=RpgMobInstanceStatus.choices,
        default=RpgMobInstanceStatus.ALIVE,
        verbose_name="Статус",
    )
    level = models.PositiveIntegerField(default=1, verbose_name="Уровень")
    current_hp = models.PositiveIntegerField(default=1, verbose_name="Текущее HP")
    max_hp = models.PositiveIntegerField(default=1, verbose_name="Макс. HP")
    x = models.FloatField(default=0, verbose_name="X")
    y = models.FloatField(default=0, verbose_name="Y")
    payload_json = models.JSONField(default=dict, blank=True, verbose_name="Снапшот/доп. данные")
    spawned_at = models.DateTimeField(default=timezone.now, verbose_name="Появился")
    died_at = models.DateTimeField(null=True, blank=True, verbose_name="Умер")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлен")

    class Meta:
        db_table = "rpg2_mob_world_instance"
        verbose_name = "RPG2: живой моб"
        verbose_name_plural = "RPG2: живые мобы"
        ordering = ["map_id", "status", "instance_key"]
        indexes = [
            models.Index(fields=["map_id", "status"], name="rpg2_mob_inst_map_status_idx"),
            models.Index(fields=["nakama_match_id"], name="rpg2_mob_inst_match_idx"),
        ]

    def __str__(self):
        return f"{self.instance_key}: {self.mob.code} ({self.status})"


class RpgMobLootDrop(models.Model):
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.CASCADE,
        related_name="loot_drops",
        verbose_name="Моб",
    )
    item = models.ForeignKey(
        "rpg.RpgItemTemplate",
        on_delete=models.PROTECT,
        related_name="mob_loot_drops",
        verbose_name="Предмет",
    )
    min_quantity = models.PositiveIntegerField(default=1, verbose_name="Мин. количество")
    max_quantity = models.PositiveIntegerField(default=1, verbose_name="Макс. количество")
    drop_chance_percent = models.PositiveIntegerField(
        default=100,
        validators=[MaxValueValidator(100)],
        verbose_name="Шанс, %",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    condition_json = models.JSONField(default=dict, blank=True, verbose_name="Условия")
    sort_order = models.PositiveIntegerField(default=100, verbose_name="Порядок")

    class Meta:
        db_table = "rpg2_mob_loot_drop"
        verbose_name = "RPG2: дроп моба"
        verbose_name_plural = "RPG2: дроп мобов"
        ordering = ["mob", "sort_order", "id"]
        indexes = [
            models.Index(fields=["mob", "is_active"], name="rpg2_loot_mob_active_idx"),
            models.Index(fields=["item"], name="rpg2_loot_item_idx"),
        ]

    def __str__(self):
        return f"{self.mob.code} -> {self.item.code} ({self.drop_chance_percent}%)"

    def clean(self):
        super().clean()
        if self.max_quantity < self.min_quantity:
            raise ValidationError({"max_quantity": "Максимум не может быть меньше минимума."})
        if self.item_id and not self.item.is_stackable and self.max_quantity != 1:
            raise ValidationError({"max_quantity": "Для нестакуемого предмета максимум должен быть 1."})


class RpgPveBattleResultLog(models.Model):
    """Аудит результата боя, который присылает Nakama после authoritative PvE match."""

    character = models.ForeignKey(
        "rpg.RpgCharacter",
        on_delete=models.CASCADE,
        related_name="pve_battle_logs",
        verbose_name="Персонаж",
    )
    mob = models.ForeignKey(
        "rpg.RpgMobTemplate",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pve_battle_logs",
        verbose_name="Моб",
    )
    spawn_point = models.ForeignKey(
        "rpg.RpgMobSpawnPoint",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pve_battle_logs",
        verbose_name="Спавн",
    )
    nakama_match_id = models.CharField(max_length=160, db_index=True, verbose_name="Nakama match id")
    status = models.CharField(max_length=20, choices=RpgPveBattleStatus.choices, verbose_name="Статус")
    finish_reason = models.CharField(max_length=30, choices=RpgPveFinishReason.choices, blank=True, default="", verbose_name="Причина")

    player_snapshot_json = models.JSONField(default=dict, blank=True, verbose_name="Снапшот игрока")
    mob_snapshot_json = models.JSONField(default=dict, blank=True, verbose_name="Снапшот моба")
    actions_json = models.JSONField(default=list, blank=True, verbose_name="Лог действий")
    rewards_json = models.JSONField(default=dict, blank=True, verbose_name="Награды")
    error_text = models.TextField(blank=True, default="", verbose_name="Ошибка")

    started_at = models.DateTimeField(null=True, blank=True, verbose_name="Старт")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Финиш")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")

    class Meta:
        db_table = "rpg2_pve_battle_result_log"
        verbose_name = "RPG2: PvE результат боя"
        verbose_name_plural = "RPG2: PvE результаты боев"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["character", "created_at"], name="rpg2_pve_log_char_date_idx"),
            models.Index(fields=["status", "created_at"], name="rpg2_pve_log_status_idx"),
        ]

    def __str__(self):
        return f"{self.character} vs {self.mob or 'mob'} [{self.status}]"
