// Nakama JavaScript Runtime module for RPG2 single dynamic world.
// One authoritative match contains: players, mobs, combat and world drops.

var MODULE_NAME = 'rpg_world_match';
var RIFT_MODULE_NAME = 'rpg_rift_match';

var console = {
  log: function () {},
  warn: function () {},
  error: function () {}
};

var GATHER_RADIUS = 30;
var FISHING_GATHER_RADIUS = 260;
var WORLD_SNAPSHOT_MOB_RADIUS = 1800;
var WORLD_SNAPSHOT_STATIC_RADIUS = 1500;
var WORLD_SNAPSHOT_RIFT_RADIUS = 3000;
var WORLD_SNAPSHOT_MAX_MOBS = 90;
var WORLD_SNAPSHOT_MAX_STATIC = 120;
var WORLD_SNAPSHOT_FALLBACK_MOBS = 35;
var WORLD_SNAPSHOT_MIN_MOBS = 12;
var WORLD_SNAPSHOT_PLAYER_RADIUS = 1800;
var WORLD_SNAPSHOT_MAX_PLAYERS = 48;
var WORLD_DYNAMIC_SNAPSHOT_INTERVAL_MS = 90;
var PLAYER_CHARACTER_REFRESH_INTERVAL_MS = 5000;
var MOB_AGGRO_SCAN_INTERVAL_MS = 550;
var WORLD_BROADCAST_WARN_BYTES = 12000;
var WORLD_BROADCAST_HARD_LIMIT_BYTES = 60000;

var OpCode = {
  PlayerInput: 1,
  UseSkill: 2,
  PickupDrop: 3,
  GatherResource: 4,
  TogglePvp: 6,

  WorldSnapshot: 10,
  PlayerState: 11,
  MobState: 12,

  SkillResult: 20,
  MobHit: 21,
  PlayerHit: 22,
  MobDied: 23,
  MobRespawned: 24,
  PlayerDied: 25,
  PlayerRespawned: 26,

  // Used both as server->client event and client->server external Django drop push.
  DropCreated: 30,
  DropPicked: 31,

  ResourceState: 32,
  ResourceDepleted: 33,
  ResourceRespawned: 34,

  CraftItem: 5,
  PartySync: 7,
  CraftResult: 35,
  StationState: 36,

  TradeInvite: 40,
  PvpState: 41,
  PvpAttackVisual: 42,


  RiftState: 50,
  RiftSpawned: 51,
  RiftClaimed: 52,
  RiftExpired: 53,
  RiftEnterResult: 54,

  RiftSnapshot: 60,
  RiftTimer: 61,
  RiftRoomComplete: 62,
  RiftCompleted: 63,
  RiftFailed: 64,

  Error: 90
};

function InitModule(ctx, logger, nk, initializer) {
  initializer.registerRpc('rpg_join_world', rpcJoinWorld);
  initializer.registerMatch(MODULE_NAME, {
    matchInit: matchInit,
    matchJoinAttempt: matchJoinAttempt,
    matchJoin: matchJoin,
    matchLeave: matchLeave,
    matchLoop: matchLoop,
    matchTerminate: matchTerminate,
    matchSignal: matchSignal
  });

  initializer.registerRpc('rpg_join_rift', rpcJoinRift);
  initializer.registerMatch(RIFT_MODULE_NAME, {
    matchInit: riftMatchInit,
    matchJoinAttempt: riftMatchJoinAttempt,
    matchJoin: riftMatchJoin,
    matchLeave: riftMatchLeave,
    matchLoop: riftMatchLoop,
    matchTerminate: riftMatchTerminate,
    matchSignal: matchSignal
  });

  logger.info('RPG2 single dynamic world module loaded.');
}

function env(ctx, key, fallback) {
  if (ctx.env && ctx.env[key]) return ctx.env[key];
  return fallback;
}

function isDebugLoggingEnabled(ctx) {
  var value = String(env(ctx, 'RPG_NAKAMA_DEBUG', '') || '').toLowerCase();
  return value === '1' || value === 'true' || value === 'yes' || value === 'on';
}

function utf8ByteLength(text) {
  text = String(text || '');
  var bytes = 0;

  for (var i = 0; i < text.length; i++) {
    var code = text.charCodeAt(i);

    if (code < 0x80) {
      bytes += 1;
    } else if (code < 0x800) {
      bytes += 2;
    } else if (code >= 0xd800 && code <= 0xdbff) {
      bytes += 4;
      i += 1;
    } else {
      bytes += 3;
    }
  }

  return bytes;
}

function broadcastJson(dispatcher, logger, opCode, payload, presences, sender, reliable, label) {
  var text = JSON.stringify(payload || {});
  var size = utf8ByteLength(text);

  if (size > WORLD_BROADCAST_WARN_BYTES && logger) {
    logger.error(
      'Nakama broadcast large op=%s label=%s bytes=%s chars=%s presences=%s',
      opCode,
      label || '',
      size,
      text.length,
      presences ? presences.length : 0
    );
  }

  if (size > WORLD_BROADCAST_HARD_LIMIT_BYTES) {
    if (logger) {
      logger.error(
        'Nakama broadcast skipped op=%s label=%s bytes=%s hardLimit=%s',
        opCode,
        label || '',
        size,
        WORLD_BROADCAST_HARD_LIMIT_BYTES
      );
    }
    return false;
  }

  dispatcher.broadcastMessage(opCode, text, presences || null, sender || null, reliable !== false);
  return true;
}

function djangoBaseUrl(ctx) {
  var base = env(ctx, 'RPG_DJANGO_BASE_URL', 'https://skilltag.ru/rpg');
  if (base.endsWith('/')) base = base.slice(0, -1);
  return base;
}

function djangoSecret(ctx) {
  return env(ctx, 'RPG_NAKAMA_SECRET', 'change-me-long-random-secret');
}

function httpPostJson(ctx, nk, logger, path, body) {
  var url = djangoBaseUrl(ctx) + path;

  var headers = {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
    'X-RPG-Nakama-Secret': djangoSecret(ctx)
  };

  if (isDebugLoggingEnabled(ctx)) {
    logger.info('Django POST %s', url);
  }

  var response = nk.httpRequest(
    url,
    'post',
    headers,
    JSON.stringify(body || {}),
    10000
  );

  if (response.code < 200 || response.code >= 300) {
    throw Error('Django HTTP ' + response.code + ' at ' + path + ': ' + response.body);
  }

  var data = null;

  try {
    data = JSON.parse(response.body || '{}');
  } catch (e) {
    throw Error('Django returned invalid JSON at ' + path + ': ' + response.body);
  }

  if (!data || typeof data !== 'object') {
    throw Error('Django returned empty/null JSON at ' + path + ': ' + response.body);
  }

  if (!data.ok) {
    throw Error('Django error at ' + path + ': ' + JSON.stringify(data.error || data));
  }

  return data;
}


function applyCharacterPayloadToPlayer(player, character) {
  if (!player || !character) return;

  var stats = character.stats || character.total_stats || player.stats || {};

  player.hp = Number(character.current_hp != null ? character.current_hp : (character.hp != null ? character.hp : player.hp));
  player.mana = Number(character.current_mana != null ? character.current_mana : (character.mana != null ? character.mana : player.mana));
  player.stamina = Number(character.current_stamina != null ? character.current_stamina : (character.stamina != null ? character.stamina : player.stamina));

  player.maxHp = Number(stats.max_hp != null ? stats.max_hp : (character.max_hp != null ? character.max_hp : player.maxHp));
  player.maxMana = Number(stats.max_mana != null ? stats.max_mana : (character.max_mana != null ? character.max_mana : player.maxMana));
  player.maxStamina = Number(stats.max_stamina != null ? stats.max_stamina : (character.max_stamina != null ? character.max_stamina : player.maxStamina));

  player.stats = stats;

  player.activeSkills = normalizePlayerSkills(getCharacterActiveSkillItems(character));
  player.basicAttackProfile = character.basic_attack_profile || character.basicAttackProfile || player.basicAttackProfile || null;

  player.basicAttackStatusEffectsOnHit = character.basic_attack_status_effects_on_hit || character.basicAttackStatusEffectsOnHit || [];
  var djangoActive = character.active_status_effects || character.activeStatusEffects || [];
  player.equippedStatusEffects = character.equipped_status_effects || character.equippedStatusEffects || [];
  player.effects = mergeRuntimeAndPersistentEffects(
    player.effects || [],
    normalizePlayerPersistentRuntimeEffects(character),
    getCharacterPersistentStatusEffectCodes(character)
  );
  player.activeStatusEffects = filterDjangoActiveEffectsForNakamaRuntime(djangoActive, player.effects);
  ensureActorPeriodicEffectsReady(player, 'player');
}

function getCharacterPersistentStatusEffects(character) {
  if (!character || typeof character !== 'object') return [];

  var active = character.active_status_effects || character.activeStatusEffects || [];
  var equipped = character.equipped_status_effects || character.equippedStatusEffects || [];
  var result = [];

  if (!Array.isArray(active)) active = active ? [active] : [];
  if (!Array.isArray(equipped)) equipped = equipped ? [equipped] : [];

  for (var i = 0; i < active.length; i++) {
    if (active[i]) result.push(active[i]);
  }

  for (var j = 0; j < equipped.length; j++) {
    if (equipped[j]) result.push(equipped[j]);
  }

  return result;
}

function getCharacterPersistentStatusEffectCodes(character) {
  var effects = getCharacterPersistentStatusEffects(character);
  var codes = {};

  for (var i = 0; i < effects.length; i++) {
    var effect = effects[i] || {};
    var template = effect.template || effect.effect || {};
    var code = String(effect.code || effect.status_effect_code || effect.statusEffectCode || template.code || '');
    if (code) codes[code] = true;
  }

  return codes;
}

function serializePlayerResources(player) {
  return {
    character_id: player.characterId,
    characterId: player.characterId,

    hp: player.hp,
    maxHp: player.maxHp,
    mana: player.mana,
    maxMana: player.maxMana,
    stamina: player.stamina,
    maxStamina: player.maxStamina,

    current_hp: player.hp,
    max_hp: player.maxHp,
    current_mana: player.mana,
    max_mana: player.maxMana,
    current_stamina: player.stamina,
    max_stamina: player.maxStamina,

    currentHp: player.hp,
    currentMana: player.mana,
    currentStamina: player.stamina,

    total_stats: player.stats || {},
    stats: player.stats || {}
  };
}

function serializeCompactCharacterResources(character) {
  if (!character) return null;
  var stats = character.stats || character.total_stats || {};

  return {
    character_id: character.character_id || character.characterId || character.id || null,
    characterId: character.characterId || character.character_id || character.id || null,
    hp: character.hp != null ? character.hp : character.current_hp,
    current_hp: character.current_hp != null ? character.current_hp : character.hp,
    currentHp: character.currentHp != null ? character.currentHp : (character.current_hp != null ? character.current_hp : character.hp),
    max_hp: character.max_hp != null ? character.max_hp : stats.max_hp,
    maxHp: character.maxHp != null ? character.maxHp : (character.max_hp != null ? character.max_hp : stats.max_hp),
    mana: character.mana != null ? character.mana : character.current_mana,
    current_mana: character.current_mana != null ? character.current_mana : character.mana,
    currentMana: character.currentMana != null ? character.currentMana : (character.current_mana != null ? character.current_mana : character.mana),
    max_mana: character.max_mana != null ? character.max_mana : stats.max_mana,
    maxMana: character.maxMana != null ? character.maxMana : (character.max_mana != null ? character.max_mana : stats.max_mana),
    stamina: character.stamina != null ? character.stamina : character.current_stamina,
    current_stamina: character.current_stamina != null ? character.current_stamina : character.stamina,
    currentStamina: character.currentStamina != null ? character.currentStamina : (character.current_stamina != null ? character.current_stamina : character.stamina),
    max_stamina: character.max_stamina != null ? character.max_stamina : stats.max_stamina,
    maxStamina: character.maxStamina != null ? character.maxStamina : (character.max_stamina != null ? character.max_stamina : stats.max_stamina),
    stats: stats,
    total_stats: stats,
    active_status_effects: serializeCompactStatusEffects(character.active_status_effects || character.activeStatusEffects || []),
    activeStatusEffects: serializeCompactStatusEffects(character.active_status_effects || character.activeStatusEffects || []),
    equipped_status_effects: serializeCompactStatusEffects(character.equipped_status_effects || character.equippedStatusEffects || []),
    equippedStatusEffects: serializeCompactStatusEffects(character.equipped_status_effects || character.equippedStatusEffects || [])
  };
}

function getCharacterActiveSkillItems(character) {
  if (!character || typeof character !== 'object') return [];

  var candidates = [
    character.active_weapon_skills,
    character.activeWeaponSkills,
    character.active_weapon_skill_slots,
    character.activeWeaponSkillSlots,
    character.weapon_skills,
    character.weaponSkills,
    character.skills
  ];

  var best = [];
  var bestScore = 0;

  for (var i = 0; i < candidates.length; i++) {
    var candidate = candidates[i];
    if (!Array.isArray(candidate)) continue;

    var score = 0;
    for (var j = 0; j < candidate.length; j++) {
      var normalized = normalizePlayerSkill(candidate[j], j);
      if (getSkillCode(normalized)) score += 1;
    }

    if (score > bestScore) {
      best = candidate;
      bestScore = score;
    }
  }

  return best;
}

function isStatusEffectSkill(skill) {
  if (!skill) return false;
  return String(skill.source || '') === 'status_effect' ||
    String(skill.source || '') === 'equipment_status_effect' ||
    Boolean(skill.status_effect_code || skill.statusEffectCode || skill.status_effect_id || skill.statusEffectId);
}

function firstPresentStatusValue(source, keys) {
  if (!source || typeof source !== 'object') return null;

  for (var i = 0; i < keys.length; i++) {
    var value = source[keys[i]];
    if (value !== undefined && value !== null && value !== '') return value;
  }

  return null;
}

function getStatusSkillExpiresAtMs(skill) {
  if (!isStatusEffectSkill(skill)) return 0;

  var rawExpiresAt = skill.status_effect_expires_at || skill.statusEffectExpiresAt;
  if (typeof rawExpiresAt === 'string' && rawExpiresAt) {
    var parsed = Date.parse(rawExpiresAt);
    if (isFinite(parsed)) return parsed;
  }

  var remainingValue = firstPresentStatusValue(skill, ['status_effect_remaining_ms', 'statusEffectRemainingMs']);
  if (remainingValue !== null) {
    var remainingMs = Number(remainingValue);
    if (isFinite(remainingMs) && remainingMs >= 0) {
      return Date.now() + remainingMs;
    }
  }

  return 0;
}

function isExpiredStatusSkill(skill) {
  var expiresAt = getStatusSkillExpiresAtMs(skill);
  return expiresAt > 0 && expiresAt <= Date.now();
}

function collectStatusSkillBackingEffects(player) {
  var result = [];
  var active = player.activeStatusEffects || player.active_status_effects || [];
  var equipped = player.equippedStatusEffects || player.equipped_status_effects || [];

  if (!Array.isArray(active)) active = active ? [active] : [];
  if (!Array.isArray(equipped)) equipped = equipped ? [equipped] : [];

  for (var a = 0; a < active.length; a++) {
    if (active[a]) result.push(active[a]);
  }
  for (var e = 0; e < equipped.length; e++) {
    if (equipped[e]) result.push(equipped[e]);
  }

  return result;
}

function playerHasStatusEffectForSkill(player, skill) {
  if (!isStatusEffectSkill(skill)) return true;

  var code = String(skill.status_effect_code || skill.statusEffectCode || '');
  var id = String(skill.status_effect_id || skill.statusEffectId || '');
  var skillExpired = isExpiredStatusSkill(skill);
  var active = collectStatusSkillBackingEffects(player);

  for (var i = 0; i < active.length; i++) {
    var effect = active[i] || {};
    var template = effect.template || {};
    var effectCode = String(effect.code || effect.status_effect_code || effect.statusEffectCode || template.code || '');
    var effectId = String(effect.id || '');
    var remainingValue = firstPresentStatusValue(effect, ['remaining_ms', 'remainingMs']);
    var expiresAt = effect.expires_at || effect.expiresAt;

    if (remainingValue !== null) {
      var remainingMs = Number(remainingValue);
      if (isFinite(remainingMs) && remainingMs <= 0) continue;
    }
    if (expiresAt && isFinite(Date.parse(expiresAt)) && Date.parse(expiresAt) <= Date.now()) continue;
    if (code && effectCode === code) return true;
    if (id && effectId === id) return true;
  }

  if (skillExpired) return false;

  return getStatusSkillExpiresAtMs(skill) > Date.now();
}

function ensurePlayerStatusSkillAvailable(ctx, logger, nk, state, player, skill) {
  if (!isStatusEffectSkill(skill)) return true;
  if (playerHasStatusEffectForSkill(player, skill)) return true;

  refreshPlayerFromDjango(ctx, nk, logger, state, player);
  return playerHasStatusEffectForSkill(player, skill);
}

function firstStatusObject() {
  for (var i = 0; i < arguments.length; i++) {
    var value = arguments[i];
    if (value && typeof value === 'object' && !Array.isArray(value)) return value;
  }
  return {};
}

function mergeStatusStatMaps() {
  var result = {};

  for (var i = 0; i < arguments.length; i++) {
    var source = arguments[i];
    if (!source || typeof source !== 'object' || Array.isArray(source)) continue;

    for (var key in source) {
      if (source[key] == null || source[key] === '') continue;
      var value = Number(source[key]);
      if (!isFinite(value)) continue;
      result[key] = Number(result[key] || 0) + value;
    }
  }

  return result;
}

function getStatusPayloadSection(payload, keys) {
  payload = payload || {};

  for (var i = 0; i < keys.length; i++) {
    var section = payload[keys[i]];
    if (section && typeof section === 'object' && !Array.isArray(section)) return section;
  }

  return {};
}

function resolveStatusEffectPayload(spec) {
  if (!spec || typeof spec !== 'object') return {};

  var nestedPayload = spec.payload && typeof spec.payload === 'object' ? spec.payload : {};
  var statusEffect = nestedPayload.statusEffect && typeof nestedPayload.statusEffect === 'object'
    ? nestedPayload.statusEffect
    : null;
  var template = spec.template && typeof spec.template === 'object' ? spec.template : null;
  var effectTemplate = spec.effect && typeof spec.effect === 'object' ? spec.effect : null;

  return firstStatusObject(
    spec.effect_payload_json,
    spec.effectPayloadJson,
    spec.effectPayload,
    statusEffect && statusEffect.effect_payload_json,
    statusEffect && statusEffect.effectPayloadJson,
    statusEffect && statusEffect.effectPayload,
    template && template.effect_payload_json,
    template && template.effectPayloadJson,
    template && template.effectPayload,
    effectTemplate && effectTemplate.effect_payload_json,
    effectTemplate && effectTemplate.effectPayloadJson,
    effectTemplate && effectTemplate.effectPayload,
    nestedPayload.effect_payload_json,
    nestedPayload.effectPayloadJson
  ) || {};
}

// Fallback templates when combat payload arrives as bare codes (no effect_payload_json).
// Without these, bleeding/burning/poisoned stay kind=debuff with tickPower=0 and never tick.
var STATUS_EFFECT_BUILTIN_SPECS = {
  bleeding: {
    code: 'bleeding',
    title: 'Кровотечение',
    effect_type: 'debuff',
    target_type: 'enemy',
    base_duration_seconds: 9,
    tick_interval_seconds: 1,
    max_stacks: 5,
    effect_payload_json: {
      dot: {
        code: 'bleeding',
        power: 3,
        damage_type: 'physical',
        duration_seconds: 9,
        tick_seconds: 1,
        max_stacks: 5
      }
    }
  },
  burning: {
    code: 'burning',
    title: 'Горение',
    effect_type: 'debuff',
    target_type: 'enemy',
    base_duration_seconds: 8,
    tick_interval_seconds: 1,
    max_stacks: 5,
    effect_payload_json: {
      dot: {
        code: 'burning',
        power: 4,
        damage_type: 'fire',
        duration_seconds: 8,
        tick_seconds: 1,
        max_stacks: 5
      }
    }
  },
  poisoned: {
    code: 'poisoned',
    title: 'Отравление',
    effect_type: 'debuff',
    target_type: 'enemy',
    base_duration_seconds: 12,
    tick_interval_seconds: 1.5,
    max_stacks: 4,
    effect_payload_json: {
      dot: {
        code: 'poisoned',
        power: 3,
        damage_type: 'poison',
        duration_seconds: 12,
        tick_seconds: 1.5,
        max_stacks: 4
      }
    }
  }
};

function getBuiltinStatusEffectSpec(code) {
  if (!code) return null;
  return STATUS_EFFECT_BUILTIN_SPECS[String(code)] || null;
}

function hasDotPayloadInStatusPayload(payload) {
  if (!payload || typeof payload !== 'object') return false;

  var dotSection = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
  if (dotSection && Object.keys(dotSection).length > 0) return true;

  var dotValue = payload.dot;
  if (dotValue == null) return false;
  if (typeof dotValue === 'object') return Object.keys(dotValue).length > 0;
  return true;
}

function hasHotPayloadInStatusPayload(payload) {
  if (!payload || typeof payload !== 'object') return false;

  var hotSection = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'healing_over_time', 'healingOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);
  if (hotSection && Object.keys(hotSection).length > 0) return true;

  var hotValue = payload.hot;
  if (hotValue == null) return false;
  if (typeof hotValue === 'object') return Object.keys(hotValue).length > 0;
  return true;
}

function ensurePeriodicEffectShape(effect) {
  if (!effect || typeof effect !== 'object') return effect;

  effect = enrichStatusEffectSpec(effect);

  var payload = resolveStatusEffectPayload(effect);

  var dotSection = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
  var hotSection = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'healing_over_time', 'healingOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);

  if (hasDotPayloadInStatusPayload(payload)) {
    effect.kind = 'dot';
    effect.type = 'dot';
    effect.damageType = String(dotSection.damage_type || dotSection.damageType || effect.damageType || effect.damage_type || 'physical');
    effect.damage_type = effect.damageType;
    var dotPower = Number(
      dotSection.power ||
      dotSection.amount ||
      dotSection.value ||
      dotSection.damage ||
      (typeof payload.dot !== 'object' ? payload.dot : 0) ||
      effect.tickPower ||
      effect.tick_power ||
      effect.power ||
      1
    );
    effect.power = dotPower;
    effect.tickPower = dotPower;
    effect.tick_power = dotPower;
  } else if (hasHotPayloadInStatusPayload(payload)) {
    effect.kind = 'hot';
    effect.type = 'hot';
    effect.damageType = 'healing';
    effect.damage_type = 'healing';
    var hotPower = Number(
      hotSection.power ||
      hotSection.amount ||
      hotSection.value ||
      hotSection.hp ||
      hotSection.healing ||
      (typeof payload.hot !== 'object' ? payload.hot : 0) ||
      effect.tickPower ||
      effect.tick_power ||
      effect.power ||
      1
    );
    effect.power = hotPower;
    effect.tickPower = hotPower;
    effect.tick_power = hotPower;
  }

  if (!effect.effect_payload_json || !Object.keys(effect.effect_payload_json).length) {
    effect.effect_payload_json = payload;
    effect.effectPayloadJson = payload;
    effect.effectPayload = payload;
  }

  var tickMs = getStatusTickMs(effect, payload, 1000);
  effect.tickMs = tickMs;
  effect.tick_ms = tickMs;

  var durationMs = getStatusDurationMs(effect, payload, Number(effect.base_duration_seconds || effect.baseDurationSeconds || 0));
  if (!durationMs) {
    durationMs = getStatusDurationMs(effect, payload, 9);
  }
  if (durationMs > 0) {
    effect.durationMs = durationMs;
    if (!Number(effect.expiresAt || effect.expires_at || 0)) {
      effect.expiresAt = Date.now() + durationMs;
      effect.expires_at = effect.expiresAt;
    }
  }

  return effect;
}

function enrichStatusEffectSpec(spec) {
  if (!spec) return spec;

  if (typeof spec === 'string') {
    var builtinFromCode = getBuiltinStatusEffectSpec(spec);
    if (builtinFromCode) {
      return enrichStatusEffectSpec(builtinFromCode);
    }
    return {
      code: spec,
      status_effect_code: spec,
      statusEffectCode: spec
    };
  }

  if (typeof spec !== 'object') return spec;

  var template = spec.template && typeof spec.template === 'object' ? spec.template : null;
  if (!template && spec.effect && typeof spec.effect === 'object') template = spec.effect;

  var nested = spec.payload && spec.payload.statusEffect && typeof spec.payload.statusEffect === 'object'
    ? spec.payload.statusEffect
    : null;

  var merged = {};
  if (template) {
    for (var tkey in template) merged[tkey] = template[tkey];
  }
  if (nested) {
    for (var nkey in nested) {
      if (merged[nkey] == null) merged[nkey] = nested[nkey];
    }
  }
  for (var skey in spec) merged[skey] = spec[skey];

  var payload = firstStatusObject(
    merged.effect_payload_json,
    merged.effectPayloadJson,
    merged.effectPayload,
    template && template.effect_payload_json,
    template && template.effectPayloadJson,
    template && template.effectPayload,
    nested && nested.effect_payload_json,
    nested && nested.effectPayloadJson,
    nested && nested.effectPayload
  );
  if (payload && Object.keys(payload).length) {
    merged.effect_payload_json = payload;
    merged.effectPayloadJson = payload;
    merged.effectPayload = payload;
  }

  var statModifiers = firstStatusObject(
    merged.stat_modifiers_json,
    merged.statModifiersJson,
    merged.statModifiers,
    template && template.stat_modifiers_json,
    template && template.statModifiersJson,
    nested && nested.stat_modifiers_json,
    nested && nested.statModifiersJson
  );
  if (statModifiers && Object.keys(statModifiers).length) {
    merged.stat_modifiers_json = statModifiers;
    merged.statModifiersJson = statModifiers;
    merged.statModifiers = statModifiers;
  }

  if (!merged.target_type && !merged.targetType) {
    merged.target_type = (template && template.target_type) || (template && template.targetType) || (nested && nested.target_type) || (nested && nested.targetType) || '';
    merged.targetType = merged.target_type;
  }

  var mergedCode = String(merged.code || merged.status_effect_code || merged.statusEffectCode || '');
  var mergedPayload = firstStatusObject(
    merged.effect_payload_json,
    merged.effectPayloadJson,
    merged.effectPayload
  );
  if (mergedCode && (!mergedPayload || !Object.keys(mergedPayload).length)) {
    var builtin = getBuiltinStatusEffectSpec(mergedCode);
    if (builtin) {
      return enrichStatusEffectSpec(Object.assign({}, builtin, merged));
    }
  }

  var procChance = readStatusEffectChance(merged);
  merged.proc_chance_percent = procChance;
  merged.procChancePercent = procChance;
  merged.guaranteedProc = procChance >= 100;
  merged.guaranteed_proc = procChance >= 100;

  if (hasDotPayloadInStatusPayload(resolveStatusEffectPayload(merged))) {
    merged.kind = 'dot';
    merged.type = 'dot';
  } else if (hasHotPayloadInStatusPayload(resolveStatusEffectPayload(merged))) {
    merged.kind = 'hot';
    merged.type = 'hot';
  }

  return merged;
}

function applyStatusEffectRuntimeShape(effect) {
  effect = enrichStatusEffectSpec(effect);
  if (!effect || typeof effect !== 'object') return effect;

  var existingKind = String(effect.kind || effect.type || '').toLowerCase();
  if (
    existingKind === 'dot' ||
    existingKind === 'hot' ||
    existingKind === 'stun' ||
    existingKind === 'root' ||
    existingKind === 'silence' ||
    existingKind === 'slow' ||
    existingKind === 'shield'
  ) {
    if (!Number(effect.tickPower || effect.tick_power || 0)) {
      var fallbackPower = Math.max(
        1,
        Number(effect.power || effect.amount || effect.tick_power || effect.tickPower || 0)
      );
      effect.tickPower = fallbackPower;
      effect.tick_power = fallbackPower;
    }
    effect.type = effect.kind || effect.type;
    return ensurePeriodicEffectShape(effect);
  }

  var normalized = normalizeCharacterStatusEffects([effect]);
  if (!normalized.length) return ensurePeriodicEffectShape(effect);

  var resolved = normalized[0];
  effect.kind = resolved.kind;
  if (resolved.tickPower != null) effect.tickPower = resolved.tickPower;
  if (resolved.tickMs != null) effect.tickMs = resolved.tickMs;
  if (resolved.nextTickAt != null) effect.nextTickAt = resolved.nextTickAt;
  if (resolved.power != null) effect.power = resolved.power;
  if (resolved.damageType) effect.damageType = resolved.damageType;
  if (resolved.stats) effect.stats = resolved.stats;
  if (resolved.percentStats) effect.percentStats = resolved.percentStats;
  if (resolved.control) effect.control = resolved.control;
  if (resolved.slowPercent != null) effect.slowPercent = resolved.slowPercent;
  if (resolved.expiresAt) effect.expiresAt = resolved.expiresAt;
  if (resolved.durationMs) effect.durationMs = resolved.durationMs;
  if (resolved.maxStacks != null) {
    effect.maxStacks = resolved.maxStacks;
    effect.max_stacks = resolved.max_stacks;
  }
  if (resolved.stacks != null) effect.stacks = resolved.stacks;
  if (!effect.payload || !Object.keys(effect.payload || {}).length) effect.payload = resolved.payload;

  return ensurePeriodicEffectShape(effect);
}

function hasPeriodicStatusPayload(effect) {
  if (!effect) return false;

  var payload = resolveStatusEffectPayload(effect);

  var dotSection = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
  var hotSection = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);

  return Boolean(
    (dotSection && Object.keys(dotSection).length) ||
    (hotSection && Object.keys(hotSection).length) ||
    payload.dot != null ||
    payload.hot != null ||
    payload.regen != null
  );
}

function isPeriodicStatusEffect(effect) {
  if (!effect) return false;

  var prepared = ensurePeriodicEffectShape(applyStatusEffectRuntimeShape(enrichStatusEffectSpec(effect)));
  var kind = String(prepared.kind || prepared.type || '').toLowerCase();
  if (kind === 'dot' || kind === 'hot') {
    if (Number(prepared.tickPower || prepared.tick_power || prepared.power || 0) > 0) return true;
    return hasPeriodicStatusPayload(prepared);
  }

  if (hasPeriodicStatusPayload(prepared)) return true;

  var builtin = getBuiltinStatusEffectSpec(String(prepared.code || prepared.type || ''));
  if (builtin) {
    var builtinPayload = resolveStatusEffectPayload(builtin);
    if (hasDotPayloadInStatusPayload(builtinPayload) || hasHotPayloadInStatusPayload(builtinPayload)) return true;
  }

  var tickPower = Number(prepared.tickPower || prepared.tick_power || prepared.power || 0);
  return tickPower > 0 && kind !== 'shield';
}

function isNakamaMatchPeriodicEffect(effect) {
  return isPeriodicStatusEffect(effect);
}

function shouldPersistStatusEffectSpec(spec) {
  spec = enrichStatusEffectSpec(spec);
  var normalized = normalizeCharacterStatusEffects([spec]);
  if (!normalized.length) return true;
  return !isNakamaMatchPeriodicEffect(normalized[0]);
}

function isDjangoBackedPlayerStatusEffect(effect) {
  var kind = String((effect && effect.kind) || '').toLowerCase();
  if (kind === 'dot' || kind === 'hot') return false;

  var stats = (effect && effect.stats) || {};
  var percentStats = (effect && effect.percentStats) || (effect && effect.percent_stats) || {};

  return Boolean(
    (stats && Object.keys(stats).length) ||
    (percentStats && Object.keys(percentStats).length)
  );
}

function isNakamaRuntimeControlEffect(effect) {
  var kind = String((effect && effect.kind) || '').toLowerCase();
  return kind === 'stun' || kind === 'root' || kind === 'silence' || kind === 'slow' || kind === 'shield';
}

function isStatusHotEffect(effect) {
  if (!effect) return false;

  var kind = String(effect.kind || '').toLowerCase();
  if (kind === 'hot') return true;

  var damageType = String(effect.damageType || effect.damage_type || '').toLowerCase();
  return damageType === 'healing' || damageType === 'hot';
}

function getStatusNumber(source, keys, fallback) {
  source = source || {};

  for (var i = 0; i < keys.length; i++) {
    var value = source[keys[i]];
    if (value == null || value === '') continue;
    var numberValue = Number(value);
    if (isFinite(numberValue)) return numberValue;
  }

  return Number(fallback || 0);
}

function getStatusDurationMs(active, payload, fallbackSeconds) {
  var directMs = getStatusNumber(active, ['remaining_ms', 'remainingMs', 'duration_ms', 'durationMs'], 0);
  if (directMs > 0) return directMs;

  var directSeconds = getStatusNumber(active, ['duration_seconds', 'durationSeconds'], 0);
  if (directSeconds > 0) return directSeconds * 1000;

  var section = getStatusPayloadSection(payload, ['dot', 'hot', 'regen', 'regeneration', 'shield', 'buff', 'debuff']);
  var payloadMs = getStatusNumber(section, ['duration_ms', 'durationMs'], 0) || getStatusNumber(payload, ['duration_ms', 'durationMs'], 0);
  if (payloadMs > 0) return payloadMs;

  var payloadSeconds = getStatusNumber(section, ['duration_seconds', 'durationSeconds'], 0) || getStatusNumber(payload, ['duration_seconds', 'durationSeconds'], 0);
  if (payloadSeconds > 0) return payloadSeconds * 1000;

  return Math.max(0, Number(fallbackSeconds || 0) * 1000);
}

function getStatusTickMs(active, payload, fallbackMs) {
  var section = getStatusPayloadSection(payload, ['dot', 'hot', 'regen', 'regeneration']);
  var tickMs =
    getStatusNumber(active, ['tick_ms', 'tickMs', 'tick_interval_ms', 'tickIntervalMs'], 0) ||
    getStatusNumber(payload, ['tick_ms', 'tickMs', 'tick_interval_ms', 'tickIntervalMs'], 0) ||
    getStatusNumber(section, ['tick_ms', 'tickMs', 'tick_interval_ms', 'tickIntervalMs'], 0);
  if (tickMs > 0) return tickMs;

  var tickSeconds =
    getStatusNumber(active, ['tick_interval_seconds', 'tickIntervalSeconds', 'tick_seconds', 'tickSeconds'], 0) ||
    getStatusNumber(payload, ['tick_interval_seconds', 'tickIntervalSeconds', 'tick_seconds', 'tickSeconds'], 0) ||
    getStatusNumber(section, ['tick_interval_seconds', 'tickIntervalSeconds', 'tick_seconds', 'tickSeconds'], 0);
  if (tickSeconds > 0) return tickSeconds * 1000;

  return Math.max(100, Number(fallbackMs || 1000));
}

function normalizeCharacterStatusEffects(activeEffects) {
  var result = [];
  var now = Date.now();

  if (!Array.isArray(activeEffects)) return result;

  for (var i = 0; i < activeEffects.length; i++) {
    var active = enrichStatusEffectSpec(activeEffects[i] || {});
    var template = active.template || active.effect || {};
    var modifiers = firstStatusObject(
      active.stat_modifiers_json,
      active.statModifiersJson,
      active.statModifiers,
      template.stat_modifiers_json,
      template.statModifiersJson,
      template.statModifiers
    );
    var payload = resolveStatusEffectPayload(active);
    var visual = firstStatusObject(active.visual_json, active.visualJson, template.visual_json, template.visualJson);
    var code = String(active.code || active.status_effect_code || active.statusEffectCode || template.code || '');
    if (!code) continue;

    var level = Math.max(1, Number(active.level || 1));
    var stacks = Math.max(1, Number(active.stack_count || active.stackCount || 1));
    var durationMs = getStatusDurationMs(active, payload, 0);
    var expiresAt = durationMs > 0 ? now + durationMs : 0;
    var dotPayload = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
    var hotPayload = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'healing_over_time', 'healingOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);
    var hasDotPayload = hasDotPayloadInStatusPayload(payload);
    var hasHotPayload = hasHotPayloadInStatusPayload(payload);
    var buffPayload = getStatusPayloadSection(payload, ['buff']);
    var debuffPayload = getStatusPayloadSection(payload, ['debuff']);
    var flatStats = mergeStatusStatMaps(
      modifiers.stats,
      modifiers.flat_stats,
      modifiers.flatStats,
      buffPayload.stats,
      buffPayload.flat_stats,
      buffPayload.flatStats,
      debuffPayload.stats,
      debuffPayload.flat_stats,
      debuffPayload.flatStats
    );
    var percentStats = mergeStatusStatMaps(
      modifiers.percent_stats,
      modifiers.percentStats,
      buffPayload.percent_stats,
      buffPayload.percentStats,
      debuffPayload.percent_stats,
      debuffPayload.percentStats
    );
    var tickMs = getStatusTickMs(active, payload, 1000);
    var maxStacks = Math.max(1, Number(
      active.max_stacks ||
      active.maxStacks ||
      template.max_stacks ||
      template.maxStacks ||
      dotPayload.max_stacks ||
      dotPayload.maxStacks ||
      hotPayload.max_stacks ||
      hotPayload.maxStacks ||
      buffPayload.max_stacks ||
      buffPayload.maxStacks ||
      debuffPayload.max_stacks ||
      debuffPayload.maxStacks ||
      1
    ));

    var effect = {
      code: code,
      title: String(active.title || template.title || code),
      kind: String(active.effect_type || template.effect_type || 'buff'),
      persistent: true,
      durationMs: durationMs,
      sourceUserId: '',
      sourceMobId: '',
      skillCode: '',
      damageType: String(payload.damage_type || payload.damageType || 'physical'),
      power: Number(payload.power || 0),
      tickPower: Number(getStatusNumber(dotPayload, ['power', 'amount', 'value', 'damage', 'per_tick', 'perTick'], 0) || getStatusNumber(hotPayload, ['power', 'amount', 'value', 'hp', 'healing', 'per_tick', 'perTick'], 0) || payload.tick_power || payload.tickPower || 0),
      tickMs: tickMs,
      nextTickAt: now + tickMs,
      expiresAt: expiresAt,
      procChancePercent: readStatusEffectChance(active),
      stats: flatStats,
      percentStats: percentStats,
      control: payload.control || '',
      slowPercent: Number(payload.slow_percent || payload.slowPercent || 0),
      blockBonus: Number(payload.block_bonus || payload.blockBonus || 0),
      stacks: stacks,
      level: level,
      maxStacks: maxStacks,
      max_stacks: maxStacks,
      payload: {
        statusEffect: active,
        visual: visual
      }
    };

    if (hasDotPayload) {
      effect.kind = 'dot';
      effect.damageType = String(dotPayload.damage_type || dotPayload.damageType || effect.damageType);
      effect.power = Number(dotPayload.power || dotPayload.amount || dotPayload.value || (typeof payload.dot !== 'object' ? payload.dot : 0) || effect.power || 1);
      effect.tickPower = effect.power;
    } else if (hasHotPayload) {
      effect.kind = 'hot';
      effect.damageType = 'healing';
      effect.power = Number(hotPayload.power || hotPayload.amount || hotPayload.value || hotPayload.hp || hotPayload.healing || (typeof payload.hot !== 'object' ? payload.hot : 0) || (typeof payload.regen !== 'object' ? payload.regen : 0) || (typeof payload.regeneration !== 'object' ? payload.regeneration : 0) || effect.power || 1);
      effect.tickPower = effect.power;
    } else if (payload.shield) {
      effect.kind = 'shield';
    } else if (payload.stun_seconds || payload.stunSeconds) {
      effect.kind = 'stun';
      effect.control = 'stun';
    } else if (payload.root_seconds || payload.rootSeconds) {
      effect.kind = 'root';
      effect.control = 'root';
    } else if (payload.silence_seconds || payload.silenceSeconds) {
      effect.kind = 'silence';
      effect.control = 'silence';
    } else if (payload.slow_percent || payload.slowPercent) {
      effect.kind = 'slow';
      effect.slowPercent = Number(payload.slow_percent || payload.slowPercent || 0);
    }

    if (!hasDotPayload && !hasHotPayload) {
      var builtin = getBuiltinStatusEffectSpec(code);
      if (builtin) {
        var builtinPayload = resolveStatusEffectPayload(builtin);
        if (hasDotPayloadInStatusPayload(builtinPayload)) {
          effect.kind = 'dot';
          var builtinDot = getStatusPayloadSection(builtinPayload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
          effect.damageType = String(builtinDot.damage_type || builtinDot.damageType || effect.damageType);
          effect.power = Number(builtinDot.power || builtinDot.amount || builtinDot.value || effect.power || 1);
          effect.tickPower = effect.power;
          payload = builtinPayload;
        } else if (hasHotPayloadInStatusPayload(builtinPayload)) {
          effect.kind = 'hot';
          effect.damageType = 'healing';
          var builtinHot = getStatusPayloadSection(builtinPayload, ['hot', 'heal_over_time', 'healOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);
          effect.power = Number(builtinHot.power || builtinHot.amount || builtinHot.value || builtinHot.hp || effect.power || 1);
          effect.tickPower = effect.power;
          payload = builtinPayload;
        }
      }
    }

    if (payload && Object.keys(payload).length) {
      effect.effect_payload_json = payload;
      effect.effectPayloadJson = payload;
      effect.effectPayload = payload;
    }

    result.push(effect);
  }

  return result;
}

function normalizePlayerPersistentRuntimeEffects(character) {
  var persistent = normalizeCharacterStatusEffects(getCharacterPersistentStatusEffects(character));
  var result = [];

  for (var i = 0; i < persistent.length; i++) {
    var effect = persistent[i];
    if (!effect) continue;

    effect.stats = {};
    effect.percentStats = {};

    if (effect.kind === 'dot' || effect.kind === 'hot') {
      effect.persistent = false;
      result.push(effect);
      continue;
    }

    if (
      effect.control ||
      effect.slowPercent ||
      effect.blockBonus ||
      effect.kind === 'stun' ||
      effect.kind === 'root' ||
      effect.kind === 'silence' ||
      effect.kind === 'slow' ||
      effect.kind === 'shield'
    ) {
      result.push(effect);
    }
  }

  return result;
}

function shouldApplyStatusEffect(effect) {
  var chance = readStatusEffectChance(effect);
  if (chance >= 100) return true;
  if (chance <= 0) return false;
  return rollPercent(chance);
}

function readStatusEffectChance(effect) {
  if (!effect || typeof effect !== 'object') effect = {};
  if (effect.guaranteedProc === true || effect.guaranteed_proc === true) return 100;

  var candidates = [
    effect.procChancePercent,
    effect.proc_chance_percent,
    effect.chancePercent,
    effect.chance_percent,
    effect.applicationChancePercent,
    effect.application_chance_percent
  ];

  for (var i = 0; i < candidates.length; i++) {
    if (candidates[i] != null && candidates[i] !== '') {
      var chance = clampNumber(candidates[i], 0, 100);
      if (chance <= 0) return 100;
      return chance;
    }
  }

  return 100;
}

function getTargetEntityKind(target) {
  if (!target || typeof target !== 'object') return '';
  if (target.userId) return 'player';
  if (target.id) return 'mob';
  return '';
}

function isStatusEffectApplicableToTarget(spec, target) {
  if (!spec || !target) return false;

  var entityKind = getTargetEntityKind(target);
  if (!entityKind) return true;

  spec = enrichStatusEffectSpec(spec);
  var template = spec.template || spec.effect || {};
  var application = String(
    spec.application_target ||
    spec.applicationTarget ||
    spec.target_entity ||
    spec.targetEntity ||
    ''
  ).toLowerCase();

  var targetType = String(
    spec.target_type ||
    spec.targetType ||
    template.target_type ||
    template.targetType ||
    ''
  ).toLowerCase();

  if (entityKind === 'mob') {
    if (targetType === 'ally' || targetType === 'self' || targetType === 'player') return false;
    return true;
  }

  if (entityKind === 'player') {
    if (targetType === 'ally' || targetType === 'self' || targetType === 'player') return true;
    if (targetType === 'enemy' || targetType === 'mob' || targetType === 'area' || !targetType) return true;

    if (application === 'mob' || application === 'player') {
      return application === 'player' || application === 'mob';
    }

    return true;
  }

  return true;
}

function getStatusEffectSpecCode(spec) {
  if (typeof spec === 'string') return String(spec || '');
  if (!spec || typeof spec !== 'object') return '';

  var code = spec.status_effect_code || spec.statusEffectCode || spec.effect_code || spec.effectCode || spec.code || '';
  if (code) return String(code);

  var nested = spec.template || spec.effect || null;
  if (nested && typeof nested === 'object') {
    return String(nested.status_effect_code || nested.statusEffectCode || nested.effect_code || nested.effectCode || nested.code || '');
  }

  return '';
}

function buildAppliedStatusEffectPersistSpecs(originalSpecs, appliedEffects) {
  var result = [];
  var appliedCounts = {};

  originalSpecs = Array.isArray(originalSpecs) ? originalSpecs : (originalSpecs ? [originalSpecs] : []);
  appliedEffects = Array.isArray(appliedEffects) ? appliedEffects : [];

  for (var i = 0; i < appliedEffects.length; i++) {
    var appliedCode = getStatusEffectSpecCode(appliedEffects[i]);
    if (!appliedCode) continue;
    appliedCounts[appliedCode] = (appliedCounts[appliedCode] || 0) + 1;
  }

  for (var j = 0; j < originalSpecs.length; j++) {
    var spec = originalSpecs[j];
    var code = getStatusEffectSpecCode(spec);
    if (!code || !appliedCounts[code]) continue;

    var copy = typeof spec === 'string' ? { code: code } : {};
    if (typeof spec === 'object') {
      for (var key in spec) copy[key] = spec[key];
    }

    copy.proc_chance_percent = null;
    copy.procChancePercent = null;
    copy.chance_percent = null;
    copy.chancePercent = null;
    result.push(enrichStatusEffectSpec(copy));
    appliedCounts[code] -= 1;
  }

  for (var a = 0; a < appliedEffects.length; a++) {
    var applied = appliedEffects[a];
    var appliedCode = getStatusEffectSpecCode(applied);
    if (!appliedCode) continue;

    var alreadyIncluded = false;
    for (var r = 0; r < result.length; r++) {
      if (getStatusEffectSpecCode(result[r]) === appliedCode) {
        alreadyIncluded = true;
        break;
      }
    }
    if (alreadyIncluded) continue;

    var fallback = enrichStatusEffectSpec(typeof applied === 'object' ? applied : { code: appliedCode });
    fallback.proc_chance_percent = null;
    fallback.procChancePercent = null;
    fallback.chance_percent = null;
    fallback.chancePercent = null;
    result.push(fallback);
  }

  var filtered = [];
  for (var f = 0; f < result.length; f++) {
    if (shouldPersistStatusEffectSpec(result[f])) filtered.push(result[f]);
  }

  return filtered;
}

function filterDjangoActiveEffectsForNakamaRuntime(activeEffects, runtimeEffects) {
  activeEffects = Array.isArray(activeEffects) ? activeEffects : [];
  runtimeEffects = Array.isArray(runtimeEffects) ? runtimeEffects : [];

  var runtimePeriodicCodes = {};
  for (var i = 0; i < runtimeEffects.length; i++) {
    var runtime = runtimeEffects[i];
    if (!runtime || !isNakamaMatchPeriodicEffect(runtime)) continue;
    var code = String(runtime.code || '');
    if (code) runtimePeriodicCodes[code] = true;
  }

  if (!Object.keys(runtimePeriodicCodes).length) return activeEffects;

  var filtered = [];
  for (var j = 0; j < activeEffects.length; j++) {
    var active = activeEffects[j] || {};
    var template = active.template || active.effect || {};
    var code = String(active.code || active.status_effect_code || active.statusEffectCode || template.code || '');
    if (code && runtimePeriodicCodes[code]) continue;
    filtered.push(active);
  }

  return filtered;
}

function mergeRuntimeAndPersistentEffects(current, persistent, persistentCodes) {
  var result = [];
  var seenRuntime = {};
  var runtimeByCode = {};
  current = current || [];
  persistent = persistent || [];
  persistentCodes = persistentCodes || {};

  for (var i = 0; i < current.length; i++) {
    if (!current[i] || current[i].persistent) continue;
    var runtimeCode = String(current[i].code || '');
    var runtimeKind = String(current[i].kind || '').toLowerCase();
    // Keep Nakama-owned periodic runtime effects even when Django also tracks the same code.
    if (persistentCodes[runtimeCode] && runtimeKind !== 'dot' && runtimeKind !== 'hot') continue;
    result.push(current[i]);
    if (runtimeCode) {
      seenRuntime[runtimeCode + ':' + runtimeKind] = true;
      runtimeByCode[runtimeCode] = current[i];
    }
  }
  for (var j = 0; j < persistent.length; j++) {
    if (!persistent[j]) continue;
    var persistentCode = String(persistent[j].code || '');
    var persistentKind = String(persistent[j].kind || '').toLowerCase();
    var key = persistentCode + ':' + persistentKind;
    if (persistentCode && seenRuntime[key]) continue;

    var mergedEffect = persistent[j];
    var existingRuntime = runtimeByCode[persistentCode];
    if (existingRuntime && (persistentKind === 'dot' || persistentKind === 'hot')) {
      mergedEffect = ensurePeriodicEffectShape(applyStatusEffectRuntimeShape(enrichStatusEffectSpec(persistent[j])));
      if (!Number(mergedEffect.tickPower || mergedEffect.tick_power || 0)) {
        mergedEffect.tickPower = Number(existingRuntime.tickPower || existingRuntime.tick_power || existingRuntime.power || 1);
        mergedEffect.tick_power = mergedEffect.tickPower;
      }
      if (Number(existingRuntime.nextTickAt || 0) > 0) {
        mergedEffect.nextTickAt = existingRuntime.nextTickAt;
        mergedEffect.next_tick_at = existingRuntime.nextTickAt;
      }
      if (Number(existingRuntime.tickMs || existingRuntime.tick_ms || 0) > 0) {
        mergedEffect.tickMs = existingRuntime.tickMs || existingRuntime.tick_ms;
        mergedEffect.tick_ms = mergedEffect.tickMs;
      }
      mergedEffect.persistent = false;
    }

    result.push(mergedEffect);
    if (persistentCode) seenRuntime[key] = true;
  }

  return result;
}

function sendPlayerSkillCooldown(dispatcher, state, player, skillCode, remainingMs) {
  remainingMs = Math.max(0, Number(remainingMs || 0));

  var payload = {
    casterUserId: player.userId,
    characterId: player.characterId,
    skillCode: skillCode,
    resultType: 'cooldown',
    remainingMs: remainingMs,
    message: 'Идёт КД'
  };

  var presence = state.presences ? state.presences[player.userId] : null;

  broadcastJson(dispatcher, null, OpCode.SkillResult, payload, presence ? [presence] : null, null, true, 'SkillResult:cooldown');
}

function applyCharacterResourceDelta(ctx, nk, logger, player, delta, reason, extra) {
  extra = extra || {};

  try {
    var body = {
      characterId: player.characterId,
      hpDelta: Number(delta.hpDelta || 0),
      manaDelta: Number(delta.manaDelta || 0),
      staminaDelta: Number(delta.staminaDelta || 0),
      reason: reason || 'nakama_delta',
      payload: extra
    };

    var statusEffects =
      extra.statusEffects ||
      extra.status_effects ||
      extra.statusEffectsOnHit ||
      extra.status_effects_on_hit ||
      extra.statusEffectsOnBasicAttack ||
      extra.status_effects_on_basic_attack ||
      [];

    if (statusEffects && (!Array.isArray(statusEffects) || statusEffects.length)) {
      body.statusEffects = statusEffects;
      body.status_effects = statusEffects;
    }

    var response = httpPostJson(ctx, nk, logger, '/api/nakama/character-resource-delta/', body);

    if (response.character) {
      applyCharacterPayloadToPlayer(player, response.character);
    } else if (response.stats) {
      applyCharacterPayloadToPlayer(player, response.stats);
    }

    return response;
  } catch (e) {
    logger.error('character-resource-delta failed: %s', e.message || String(e));
    return null;
  }
}

function refreshPlayerFromDjango(ctx, nk, logger, state, player) {
  if (!player || !player.ticket) return null;

  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/character-bootstrap/', {
      ticket: player.ticket,
      nakamaUserId: player.userId,
      mapId: state.mapId
    });

    if (response.character) {
      applyCharacterPayloadToPlayer(player, response.character);
    }

    return response;
  } catch (e) {
    logger.error('character refresh failed: %s', e.message || String(e));
    return null;
  }
}

function presenceUserId(p) {
  if (!p) return '';
  return String(p.userId || p.user_id || '');
}

function presenceSessionId(p) {
  if (!p) return '';
  return String(p.sessionId || p.session_id || '');
}

function presenceUsername(p) {
  if (!p) return '';
  return String(p.username || '');
}

function messageOpCode(msg) {
  return Number(msg.opCode || msg.op_code || 0);
}

function messageSender(msg) {
  return msg.sender || msg.presence || msg.user_presence || msg.userPresence || null;
}

function messageData(msg) {
  return msg.data || msg.state || msg.payload || null;
}

function decodeData(data) {
  if (!data) return '{}';

  if (typeof data === 'string') return data;

  // Uint8Array / normal array.
  if (typeof data.length === 'number') {
    var out = '';
    for (var i = 0; i < data.length; i++) {
      out += String.fromCharCode(data[i]);
    }
    return out || '{}';
  }

  // ArrayBuffer.
  if (typeof data.byteLength === 'number') {
    try {
      var arr = new Uint8Array(data);
      var out2 = '';
      for (var j = 0; j < arr.length; j++) {
        out2 += String.fromCharCode(arr[j]);
      }
      return out2 || '{}';
    } catch (e) {
      return '{}';
    }
  }

  return '{}';
}

function sanitizeMapId(mapId) {
  mapId = String(mapId || 'default').trim();
  if (!mapId) mapId = 'default';
  if (mapId.length > 100) mapId = mapId.slice(0, 100);
  return mapId;
}

function rpcJoinWorld(ctx, logger, nk, payload) {
  logger.info('RPC rpg_join_world payload=%s', payload || '');
  var data = payload ? JSON.parse(payload) : {};
  var mapId = sanitizeMapId(data.mapId || data.map_id || 'default');

  var label = JSON.stringify({ mapId: mapId });
  var matches = nk.matchList(10, true, label, 0, 200, '');
  var matchId = null;

  var worldMatches = [];
  if (matches && matches.length > 0) {
    for (var i = 0; i < matches.length; i++) {
      var match = matches[i] || {};
      var rawLabel = match.label || '';
      var parsedLabel = {};

      try {
        parsedLabel = rawLabel ? JSON.parse(rawLabel) : {};
      } catch (e) {
        parsedLabel = {};
      }

      // matchList can return other authoritative matches. Never reuse rift
      // matches for world joins, otherwise the world client hits rift bootstrap.
      if (String(parsedLabel.mapId || '') === mapId && !parsedLabel.riftRunId) {
        worldMatches.push(match);
      } else {
        logger.info(
          'RPC rpg_join_world ignored non-world match matchId=%s label=%s',
          match.matchId || match.match_id || '',
          rawLabel
        );
      }
    }
  }

  if (worldMatches.length > 0) {
    worldMatches.sort(function (a, b) {
      return (b.size || 0) - (a.size || 0);
    });

    matchId = worldMatches[0].matchId || worldMatches[0].match_id;
  } else {
    matchId = nk.matchCreate(MODULE_NAME, { mapId: mapId });
  }

  return JSON.stringify({
    ok: true,
    matchId: matchId,
    mapId: mapId
  });
}

function matchInit(ctx, logger, nk, params) {
  var mapId = sanitizeMapId(params && (params.mapId || params.map_id) || 'default');

  var bootstrap = httpPostJson(ctx, nk, logger, '/api/nakama/world-bootstrap/', {
    mapId: mapId
  });

  var templates = {};

  for (var i = 0; i < (bootstrap.mobTemplates || []).length; i++) {
    var template = bootstrap.mobTemplates[i];
    templates[template.code] = template;
  }

  var mobs = {};

  for (var s = 0; s < (bootstrap.spawnPoints || []).length; s++) {
    var spawn = bootstrap.spawnPoints[s];
    var mobTemplate = templates[spawn.mob_code];

    if (!mobTemplate) continue;

    var count = Math.max(1, Number(spawn.max_alive || 1));

    for (var n = 0; n < count; n++) {
      var mobId = 'spawn_' + spawn.id + '_' + n;
      mobs[mobId] = createMobInstance(mobId, spawn, mobTemplate);
    }
  }

  var resources = {};

  try {
    resources = loadResourcesFromDjango(ctx, nk, logger, mapId);
  } catch (e) {
    logger.error('resources bootstrap failed: %s', e.message || String(e));
    resources = {};
  }

  var stations = {};

  try {
    stations = loadCraftingStationsFromDjango(ctx, nk, logger, mapId);
  } catch (e) {
    logger.error('crafting stations bootstrap failed: %s', e.message || String(e));
    stations = {};
  }

  var state = {
    mapId: mapId,
    emptyTicks: 0,
    tick: 0,

    mobTemplates: templates,
    spawnPoints: bootstrap.spawnPoints || [],

    mobs: mobs,
    resources: resources,
    stations: stations,
    nextResourceRefreshAt: Date.now() + 3000,
    drops: {},

    presences: {},
    players: {},
    pendingPlayers: {},

    rifts: {},
    nextRiftRefreshAt: Date.now() + 1000,
    nextDynamicSnapshotAt: 0,
  
    actions: [],
    matchId: 'dynamic_world:' + mapId,
    debug: {
      playerInputCount: 0,
      lastInputLogAt: 0
    }
  };

  return {
    state: state,
    tickRate: 10,
    label: JSON.stringify({ mapId: mapId })
  };
}

function createMobInstance(mobId, spawn, template) {
  var speed = Number(template.speed || 80);
  if (speed < 70) speed = 70;

  var aggroRange = Number(template.aggro_range_pixels || 180);
  if (aggroRange < 160) aggroRange = 160;

  var leashRange = Number(template.leash_range_pixels || 420);
  if (leashRange < aggroRange + 120) leashRange = aggroRange + 120;

  var attackRange = Number(template.attack_range_pixels || 48);
  if (attackRange < 40) attackRange = 40;

  var baseMaxHp = Number(template.max_hp || template.current_hp || 1);
  var baseMaxMana = Number(template.max_mana || template.current_mana || 0);
  var baseMaxStamina = Number(template.max_stamina || template.current_stamina || 30);

  var mob = {
    id: mobId,

    spawnId: spawn.id,
    spawnCode: spawn.code,

    templateCode: template.code,
    title: template.title,
    rank: template.rank,
    behavior: template.behavior,

    x: Number(spawn.x || 0),
    y: Number(spawn.y || 0),
    spawnX: Number(spawn.x || 0),
    spawnY: Number(spawn.y || 0),

    level: Number(spawn.level_override || template.level || 1),

    baseMaxHp: baseMaxHp,
    hp: baseMaxHp,
    maxHp: baseMaxHp,

    baseMaxMana: baseMaxMana,
    mana: baseMaxMana,
    maxMana: baseMaxMana,

    baseMaxStamina: baseMaxStamina,
    stamina: baseMaxStamina,
    maxStamina: baseMaxStamina,

    attackPower: Number(template.attack_power || 1),
    magicPower: Number(template.magic_power || 0),
    defense: Number(template.defense || 0),
    resistance: Number(template.resistance || 0),
    critChance: Number(template.crit_chance || template.critChance || 0),
    dodgeChance: Number(template.dodge_chance || template.dodgeChance || 0),
    damageType: String(template.damage_type || template.damageType || 'physical'),
    payloadJson: template.payload_json || template.payloadJson || {},
    animationsJson: template.animations_json || template.animationsJson || template.animations || {},
    speed: speed,

    aggroRange: aggroRange,
    leashRange: leashRange,
    attackRange: attackRange,
    actionCooldownMs: Number(template.action_cooldown_seconds || 1.8) * 1000,

    skills: normalizeMobSkills(template.skills || []),
    cooldowns: {},
    initialStatusEffects: template.initial_status_effects || template.initialStatusEffects || [],
    statusEffectsOnBasicAttack: template.status_effects_on_basic_attack || template.statusEffectsOnBasicAttack || [],
    effects: [],
    shields: [],

    state: 'idle',
    targetUserId: null,

    nextActionAt: 0,
    nextAggroScanAt: 0,
    aggroScanJitterMs: Math.floor(Math.random() * 180),
    respawnAt: 0,

    spriteKey: template.sprite_key || '',
    icon: template.icon || ''
  };

  applyInitialMobStatusEffects(mob);
  return mob;
}

function refreshMobResourceCapsFromEffects(mob, refill) {
  if (!mob) return;

  mob.maxHp = Number(mob.baseMaxHp || mob.maxHp || 1);
  mob.maxMana = Number(mob.baseMaxMana || mob.maxMana || 0);
  mob.maxStamina = Number(mob.baseMaxStamina || mob.maxStamina || 0);

  var maxHp = Math.max(1, Math.floor(getActorStat(mob, 'max_hp', mob.maxHp)));
  var maxMana = Math.max(0, Math.floor(getActorStat(mob, 'max_mana', mob.maxMana)));
  var maxStamina = Math.max(0, Math.floor(getActorStat(mob, 'max_stamina', mob.maxStamina)));

  mob.maxHp = maxHp;
  mob.maxMana = maxMana;
  mob.maxStamina = maxStamina;

  if (refill) {
    mob.hp = maxHp;
    mob.mana = maxMana;
    mob.stamina = maxStamina;
  } else {
    mob.hp = Math.min(Number(mob.hp || 0), maxHp);
    mob.mana = Math.min(Number(mob.mana || 0), maxMana);
    mob.stamina = Math.min(Number(mob.stamina || 0), maxStamina);
  }
}

function applyInitialMobStatusEffects(mob) {
  if (!mob) return;
  mob.effects = [];

  var specs = mob.initialStatusEffects || mob.initial_status_effects || [];
  if (!Array.isArray(specs)) specs = specs ? [specs] : [];

  for (var i = 0; i < specs.length; i++) {
    var spec = enrichStatusEffectSpec(specs[i]);
    if (!spec || statusEffectSpecGrantsSkill(spec)) continue;
    if (!shouldApplyStatusEffect(spec)) continue;
    if (!isStatusEffectApplicableToTarget(spec, mob)) continue;

    var added = tryApplyPeriodicStatusEffectFromSpec(mob, null, spec, 'mob_spawn');
    if (added) continue;

    var normalized = normalizeCharacterStatusEffects([spec]);
    if (!normalized.length) continue;

    var runtime = normalized[0];
    runtime.persistent = false;
    runtime.skillCode = runtime.skillCode || 'mob_spawn';
    added = addStatusEffect(mob, runtime);
    if (!added) continue;
  }

  refreshMobResourceCapsFromEffects(mob, true);
}

function limitString(value, maxLength) {
  value = String(value || '');
  maxLength = Number(maxLength || 0);
  if (maxLength > 0 && value.length > maxLength) return value.slice(0, maxLength);
  return value;
}

function compactRenderPayload(payload, extra) {
  payload = payload && typeof payload === 'object' ? payload : {};
  extra = extra && typeof extra === 'object' ? extra : {};
  var result = {};
  var keys = [
    'atlas', 'atlasKey', 'atlas_key',
    'atlasJson', 'atlas_json', 'atlasBasePath', 'atlas_base_path',
    'frame', 'frameKey', 'frame_key', 'sprite_frame',
    'sprite_width', 'spriteWidth', 'sprite_height', 'spriteHeight',
    'sprite_offset_x', 'spriteOffsetX', 'sprite_offset_y', 'spriteOffsetY',
    'sprite_origin_x', 'spriteOriginX', 'sprite_origin_y', 'spriteOriginY',
    'title_offset_y', 'titleOffsetY',
    'hp_offset_y', 'hpOffsetY', 'hp_text_offset_y', 'hpTextOffsetY',
    'hint_offset_y', 'hintOffsetY',
    'one_time', 'source'
  ];

  for (var i = 0; i < keys.length; i++) {
    var key = keys[i];
    if (payload[key] !== undefined && payload[key] !== null && payload[key] !== '') {
      result[key] = payload[key];
    }
  }

  for (var extraKey in extra) {
    if (extra[extraKey] !== undefined && extra[extraKey] !== null && extra[extraKey] !== '') {
      result[extraKey] = extra[extraKey];
    }
  }

  return result;
}

function normalizeResourceForWorld(resource) {
  resource = resource || {};

  var id = resource.id || resource.instanceId || resource.instance_id || resource.resourceInstanceId || '';
  var status = String(resource.status || 'ALIVE');

  return {
    id: String(id),
    instanceId: Number(resource.instanceId || resource.instance_id || id || 0),
    instanceKey: String(resource.instanceKey || resource.instance_key || ''),

    mapId: String(resource.mapId || resource.map_id || 'default'),

    code: String(resource.code || resource.resourceCode || resource.resource_code || ''),
    title: String(resource.title || resource.code || resource.resourceCode || 'Ресурс'),
    description: String(resource.description || ''),

    resourceType: String(resource.resourceType || resource.resource_type || 'TREE'),

    professionCode: String(resource.professionCode || resource.profession_code || ''),
    professionTitle: String(resource.professionTitle || resource.profession_title || ''),

    requiredLevel: Number(resource.requiredLevel || resource.required_level || 1),

    x: Number(resource.x || 0),
    y: Number(resource.y || 0),

    status: status,
    currentHp: Number(resource.currentHp != null ? resource.currentHp : (resource.current_hp != null ? resource.current_hp : 1)),
    maxHp: Number(resource.maxHp != null ? resource.maxHp : (resource.max_hp != null ? resource.max_hp : 1)),

    respawnAt: Number(resource.respawnAt || 0),

    spriteKey: String(resource.spriteKey || resource.sprite_key || ''),
    icon: String(resource.icon || ''),
    payload: compactRenderPayload(resource.payload || resource.payload_json || {})
  };
}

function serializeResource(resource) {
  return {
    id: resource.id,
    instanceId: resource.instanceId,
    instanceKey: resource.instanceKey,

    mapId: resource.mapId,

    code: resource.code,
    title: resource.title,
    description: resource.description,

    resourceType: resource.resourceType,

    professionCode: resource.professionCode,
    professionTitle: resource.professionTitle,
    requiredLevel: resource.requiredLevel,

    x: resource.x,
    y: resource.y,

    status: resource.status,
    currentHp: resource.currentHp,
    maxHp: resource.maxHp,
    respawnAt: resource.respawnAt,

    spriteKey: resource.spriteKey,
    icon: resource.icon,
    payload: compactRenderPayload(resource.payload || {})
  };
}

function loadResourcesFromDjango(ctx, nk, logger, mapId) {
  var response = httpPostJson(ctx, nk, logger, '/api/nakama/resources-bootstrap/', {
    mapId: mapId
  });

  var result = {};

  for (var i = 0; i < (response.resources || []).length; i++) {
    var resource = normalizeResourceForWorld(response.resources[i]);
    if (!resource.id) continue;
    result[resource.id] = resource;
  }

  return result;
}


function normalizeRiftForWorld(rift) {
  rift = rift || {};

  return {
    id: String(rift.riftId || rift.id || ''),
    riftId: Number(rift.riftId || rift.id || 0),
    templateCode: String(rift.templateCode || rift.template_code || ''),
    title: String(rift.title || 'Разлом'),
    description: String(rift.description || ''),
    biome: String(rift.biome || ''),
    mapId: String(rift.mapId || rift.map_id || 'default'),
    x: Number(rift.x || 0),
    y: Number(rift.y || 0),
    level: Number(rift.level || 1),
    rarity: String(rift.rarity || 'common'),
    status: String(rift.status || 'open'),
    spriteKey: String(rift.spriteKey || rift.sprite_key || ''),
    icon: String(rift.icon || ''),
    openExpiresAt: Number(rift.openExpiresAt || rift.open_expires_at || 0),
    activeUntil: Number(rift.activeUntil || rift.active_until || 0),
    remainingOpenMs: Number(rift.remainingOpenMs || 0),
    remainingActiveMs: Number(rift.remainingActiveMs || 0),
    notifyRadius: Number(rift.notifyRadius || 1200)
  };
}

function serializeRift(rift) {
  return {
    id: rift.id,
    riftId: rift.riftId,
    templateCode: rift.templateCode,
    title: rift.title,
    description: rift.description,
    biome: rift.biome,
    mapId: rift.mapId,
    x: rift.x,
    y: rift.y,
    level: rift.level,
    rarity: rift.rarity,
    status: rift.status,
    spriteKey: rift.spriteKey,
    icon: rift.icon,
    openExpiresAt: rift.openExpiresAt,
    activeUntil: rift.activeUntil,
    remainingOpenMs: rift.remainingOpenMs,
    remainingActiveMs: rift.remainingActiveMs,
    notifyRadius: rift.notifyRadius
  };
}

function loadRiftsFromDjango(ctx, nk, logger, mapId) {
  var response = httpPostJson(ctx, nk, logger, '/api/nakama/rifts-state/', {
    mapId: mapId
  });

  var result = {};

  for (var i = 0; i < (response.rifts || []).length; i++) {
    var rift = normalizeRiftForWorld(response.rifts[i]);
    if (!rift.id) continue;
    result[rift.id] = rift;
  }

  return result;
}

function updateRifts(ctx, logger, nk, dispatcher, state) {
  var now = Date.now();

  if (state.nextRiftRefreshAt && now < state.nextRiftRefreshAt) {
    return;
  }

  var oldIds = {};
  for (var oldId in state.rifts || {}) {
    oldIds[oldId] = true;
  }

  try {
    state.rifts = loadRiftsFromDjango(ctx, nk, logger, state.mapId);
  } catch (e) {
    logger.error('rifts refresh failed: %s', e.message || String(e));
    state.nextRiftRefreshAt = now + 5000;
    return;
  }

  for (var id in state.rifts) {
    if (!oldIds[id]) {
      broadcastJson(dispatcher, logger, OpCode.RiftSpawned, serializeRift(state.rifts[id]), null, null, true, 'RiftSpawned');
    }
  }

  state.nextRiftRefreshAt = now + 5000;
}


function normalizeCraftingStation(station) {
  station = station || {};
  var stationType = station.stationType || station.station_type || {};
  var id = station.stationId || station.station_id || station.id || '';
  var payload = compactRenderPayload(
    station.payload || station.payload_json || {},
    stationType.payload || stationType.payload_json || {}
  );

  return {
    id: String(id),
    stationId: Number(id || 0),
    code: String(station.code || ''),
    mapId: String(station.mapId || station.map_id || 'default'),
    x: Number(station.x || 0),
    y: Number(station.y || 0),
    interactionRadius: Number(station.interactionRadius || station.interaction_radius || 96),
    title: String(station.title || stationType.title || 'Станок'),
    stationTypeCode: String(stationType.code || station.stationTypeCode || station.station_type_code || ''),
    stationTypeTitle: String(stationType.title || station.stationTypeTitle || station.station_type_title || ''),
    spriteKey: String(stationType.spriteKey || stationType.sprite_key || station.spriteKey || station.sprite_key || ''),
    icon: String(stationType.icon || station.icon || ''),
    payload: payload
  };
}

function serializeCraftingStation(station) {
  return {
    id: station.id,
    stationId: station.stationId,
    code: station.code,
    mapId: station.mapId,
    x: station.x,
    y: station.y,
    interactionRadius: station.interactionRadius,
    title: station.title,
    stationTypeCode: station.stationTypeCode,
    stationTypeTitle: station.stationTypeTitle,
    spriteKey: station.spriteKey,
    icon: station.icon,
    payload: compactRenderPayload(station.payload || {})
  };
}

function loadCraftingStationsFromDjango(ctx, nk, logger, mapId) {
  var response = httpPostJson(ctx, nk, logger, '/api/nakama/crafting-bootstrap/', {
    mapId: mapId
  });

  var result = {};

  for (var i = 0; i < (response.stations || []).length; i++) {
    var station = normalizeCraftingStation(response.stations[i]);
    if (!station.id) continue;
    result[station.id] = station;
  }

  return result;
}

function findClosestCraftingStation(state, player, maxDistance) {
  var best = null;
  var bestD = maxDistance;

  for (var id in state.stations) {
    var station = state.stations[id];
    var d = distance(player.x, player.y, station.x, station.y);
    var allowed = Math.max(Number(station.interactionRadius || 96), maxDistance || 96);

    if (d <= allowed && d <= bestD) {
      best = station;
      bestD = d;
    }
  }

  return best;
}

function handleCraftItem(ctx, logger, nk, dispatcher, state, player, payload) {
  if (player.isDead || player.hp <= 0) return;

  payload = payload || {};

  var recipeId = Number(payload.recipeId || payload.recipe_id || 0);
  var recipeCode = String(payload.recipeCode || payload.recipe_code || '');
  var stationId = String(payload.stationId || payload.station_id || payload.stationSpawnId || payload.station_spawn_id || '');
  var station = stationId ? state.stations[stationId] : null;

  // Если клиент не передал станок, но стоит рядом со станком — подставляем ближайший.
  if (!station) {
    station = findClosestCraftingStation(state, player, 120);
  }

  // Перед любым крафтом обновляем позицию на сервере match.
  var x = Number(player.x || 0);
  var y = Number(player.y || 0);

  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/craft-item/', {
      characterId: player.characterId,
      recipeId: recipeId || null,
      recipeCode: recipeCode,
      stationSpawnId: station ? station.stationId : null,
      mapId: state.mapId,
      matchId: state.matchId || ('dynamic_world:' + state.mapId),
      x: x,
      y: y
    });

    if (response.character) {
      applyCharacterPayloadToPlayer(player, response.character);
    }

    broadcastJson(dispatcher, logger, OpCode.CraftResult, {
      ok: true,
      crafterUserId: player.userId,
      characterId: player.characterId,
      stationId: station ? station.id : '',
      stationTypeCode: station ? station.stationTypeCode : '',
      recipeId: recipeId,
      recipeCode: recipeCode,
      result: { message: response.message || 'Крафт выполнен' },
      character: response.character ? serializeCompactCharacterResources(response.character) : null
    }, null, null, true, 'CraftResult:ok');
  } catch (e) {
    var errorText = e.message || String(e);
    logger.error('craft-item Django callback failed: %s', errorText);

    broadcastJson(
      dispatcher,
      logger,
      OpCode.CraftResult,
      {
        ok: false,
        crafterUserId: player.userId,
        characterId: player.characterId,
        stationId: station ? station.id : '',
        recipeId: recipeId,
        recipeCode: recipeCode,
        error: errorText
      },
      state.presences[player.userId] ? [state.presences[player.userId]] : null,
      null,
      true,
      'CraftResult:error'
    );
  }
}



function isResourceAlive(resource) {
  return Boolean(resource && resource.status === 'ALIVE' && Number(resource.currentHp || 0) > 0);
}

function getGatherRadiusForResource(resource) {
  if (!resource) return GATHER_RADIUS;

  var payload = resource.payload || {};

  if (resource.resourceType === 'FISHING') {
    return Number(payload.fishing_radius || payload.fishingRadius || FISHING_GATHER_RADIUS);
  }

  return Number(payload.gather_radius || payload.gatherRadius || GATHER_RADIUS);
}

function findClosestAliveResource(state, player, maxDistance) {
  var best = null;
  var bestD = maxDistance;

  for (var id in state.resources) {
    var resource = state.resources[id];

    if (!isResourceAlive(resource)) continue;

    var d = distance(player.x, player.y, resource.x, resource.y);

    if (d <= bestD) {
      best = resource;
      bestD = d;
    }
  }

  return best;
}

function findClosestAliveResourceByType(state, player, maxDistance, resourceType) {
  var best = null;
  var bestD = maxDistance;

  for (var id in state.resources) {
    var resource = state.resources[id];

    if (!isResourceAlive(resource)) continue;
    if (resource.resourceType !== resourceType) continue;

    var d = distance(player.x, player.y, resource.x, resource.y);

    if (d <= bestD) {
      best = resource;
      bestD = d;
    }
  }

  return best;
}

function sendErrorToPlayer(dispatcher, state, player, message, code, payload) {
  var presence = state.presences ? state.presences[player.userId] : null;

  broadcastJson(
    dispatcher,
    null,
    OpCode.Error,
    {
      message: message || 'Ошибка',
      code: code || 'ERROR',
      payload: payload || {}
    },
    presence ? [presence] : null,
    null,
    true,
    'Error'
  );
}

function sendError(dispatcher, state, userId, code, message, payload) {
  var presence = state && state.presences ? state.presences[userId] : null;

  broadcastJson(
    dispatcher,
    null,
    OpCode.Error,
    {
      message: message || 'Ошибка',
      code: code || 'ERROR',
      payload: payload || {}
    },
    presence ? [presence] : null,
    null,
    true,
    'Error'
  );
}

function matchJoinAttempt(ctx, logger, nk, dispatcher, tick, state, presence, metadata) {
  logger.info(
    'NAKAMA WORLD JOIN ATTEMPT user=%s mapId=%s ticket_len=%s',
    presenceUserId(presence),
    state.mapId,
    String((metadata && metadata.ticket) || '').length
  );
  try {
    var userId = presenceUserId(presence);
    var ticket = metadata && metadata.ticket;

    if (!userId) {
      return { state: state, accept: false, rejectMessage: 'Missing Nakama user id.' };
    }

    if (!ticket) {
      return { state: state, accept: false, rejectMessage: 'Missing world ticket.' };
    }

    var bootstrap = httpPostJson(ctx, nk, logger, '/api/nakama/character-bootstrap/', {
      ticket: ticket,
      nakamaUserId: userId,
      mapId: state.mapId
    });

    state.pendingPlayers[userId] = {
      character: bootstrap.character,
      ticket: ticket,
      x: Number((metadata && metadata.x) || 160),
      y: Number((metadata && metadata.y) || 160)
    };

    return { state: state, accept: true };
  } catch (e) {
    logger.error('Join rejected: %s', e.message || String(e));
    return { state: state, accept: false, rejectMessage: e.message || 'Join failed.' };
  }
}

function matchJoin(ctx, logger, nk, dispatcher, tick, state, presences) {
  for (var i = 0; i < presences.length; i++) {
    var p = presences[i];
    var userId = presenceUserId(p);
    var pending = state.pendingPlayers[userId];

    if (!userId || !pending) continue;

    state.presences[userId] = p;

    var ch = pending.character;

    state.players[userId] = {
      userId: userId,
      sessionId: presenceSessionId(p),
      username: presenceUsername(p),

      characterId: ch.id,
      name: ch.name,
      level: Number(ch.level || 1),
      appearance: ch.appearance || null,
      appearanceCode: String(ch.appearanceCode || ch.appearance_code || (ch.appearance && ch.appearance.code) || ''),
      atlasKey: String((ch.appearance && (ch.appearance.atlasKey || ch.appearance.atlas_key)) || ''),
      atlasBasePath: String((ch.appearance && (ch.appearance.atlasBasePath || ch.appearance.atlas_base_path)) || ''),
      atlasJson: String((ch.appearance && (ch.appearance.atlasJson || ch.appearance.atlas_json)) || ''),
      defaultFrame: String((ch.appearance && (ch.appearance.defaultFrame || ch.appearance.default_frame)) || 'avatar1.png'),
      ticket: pending.ticket,

      x: pending.x,
      y: pending.y,

      hp: Number(ch.current_hp != null ? ch.current_hp : 1),
      maxHp: Number((ch.stats && ch.stats.max_hp) || ch.current_hp || 1),

      mana: Number(ch.current_mana || 0),
      maxMana: Number((ch.stats && ch.stats.max_mana) || ch.current_mana || 0),

      stamina: Number(ch.current_stamina || 0),
      maxStamina: Number((ch.stats && ch.stats.max_stamina) || ch.current_stamina || 0),

      stats: ch.stats || {},
      activeSkills: normalizePlayerSkills(getCharacterActiveSkillItems(ch)),
      basicAttackProfile: ch.basic_attack_profile || ch.basicAttackProfile || null,
      basicAttackStatusEffectsOnHit: ch.basic_attack_status_effects_on_hit || ch.basicAttackStatusEffectsOnHit || [],
      activeStatusEffects: ch.active_status_effects || ch.activeStatusEffects || [],
      equippedStatusEffects: ch.equipped_status_effects || ch.equippedStatusEffects || [],

      party: ch.party || null,
      partyId: Number(ch.partyId || (ch.party && (ch.party.id || ch.party.partyId)) || 0),
      partyLeaderCharacterId: Number((ch.party && (ch.party.leaderCharacterId || ch.party.leaderId)) || 0),
      partyMemberCharacterIds: extractPartyMemberCharacterIds(ch.party || null),

      cooldowns: {},
      effects: normalizePlayerPersistentRuntimeEffects(ch),
      shields: [],

      lastInputAt: Date.now(),
      inputCount: 0,

      isDead: Number(ch.current_hp != null ? ch.current_hp : 1) <= 0,
      respawnAt: Number(ch.current_hp != null ? ch.current_hp : 1) <= 0 ? Date.now() + 5000 : 0,
      respawnX: 160,
      respawnY: 160,

      pvpEnabled: false,
      pvpForced: false,
      pvpCriminal: false,
      pvpKills: 0,
      pvpDeaths: 0,
      pvpDisablePendingUntil: 0,
      pvpCombatLockUntil: 0
    };

    delete state.pendingPlayers[userId];
  }

  broadcastWorldSnapshots(dispatcher, logger, state, true, null, true);

  return { state: state };
}

function matchLeave(ctx, logger, nk, dispatcher, tick, state, presences) {
  for (var i = 0; i < presences.length; i++) {
    var userId = presenceUserId(presences[i]);

    delete state.presences[userId];
    delete state.players[userId];
    delete state.pendingPlayers[userId];
  }

  return { state: state };
}



function extractPartyMemberCharacterIds(party) {
  var ids = [];
  if (!party || !party.members) return ids;
  for (var i = 0; i < party.members.length; i++) {
    var member = party.members[i] || {};
    var id = Number(member.characterId || member.character_id || member.id || 0);
    if (id > 0 && ids.indexOf(id) === -1) ids.push(id);
  }
  return ids;
}

function handlePartySync(dispatcher, state, player, payload) {
  payload = payload || {};
  var party = payload.party || null;

  if (!party) {
    player.party = null;
    player.partyId = 0;
    player.partyLeaderCharacterId = 0;
    player.partyMemberCharacterIds = [];
  } else {
    player.party = serializeCompactParty(party);
    player.partyId = Number(party.id || party.partyId || 0);
    player.partyLeaderCharacterId = Number(party.leaderCharacterId || party.leaderId || 0);
    player.partyMemberCharacterIds = extractPartyMemberCharacterIds(party);
  }

  var presence = state.presences ? state.presences[player.userId] : null;
  if (presence) {
    broadcastWorldSnapshots(dispatcher, null, state, true, [presence], true);
  }
}

function playersInSameParty(attacker, target) {
  if (!attacker || !target) return false;
  var a = Number(attacker.partyId || 0);
  var b = Number(target.partyId || 0);
  return a > 0 && b > 0 && a === b;
}

function buildPartyRewardParticipants(state, killer, mob) {
  var result = [];
  for (var userId in state.players) {
    var player = state.players[userId];
    if (!player || !player.characterId) continue;

    var sameParty = playersInSameParty(killer, player);
    var isKiller = player.userId === killer.userId || Number(player.characterId || 0) === Number(killer.characterId || 0);
    if (!sameParty && !isKiller) continue;

    var d = distance(player.x, player.y, mob.x, mob.y);
    result.push({
      userId: player.userId,
      sessionId: player.sessionId || '',
      characterId: Number(player.characterId || 0),
      name: player.name || player.username || '',
      level: Number(player.level || (player.stats && player.stats.level) || 1),
      x: Number(player.x || 0),
      y: Number(player.y || 0),
      hp: Number(player.hp || 0),
      maxHp: Number(player.maxHp || 1),
      partyId: Number(player.partyId || 0),
      distanceToMob: d,
      online: true
    });
  }
  return result;
}

function findPlayerByCharacterId(state, characterId) {
  characterId = Number(characterId || 0);
  if (!characterId) return null;

  for (var uid in state.players) {
    var player = state.players[uid];
    if (Number(player.characterId || 0) === characterId) {
      return player;
    }
  }

  return null;
}

function handleTradeInvite(ctx, logger, nk, dispatcher, state, requester, payload) {
  payload = payload || {};

  var tradeId = Number(payload.tradeId || payload.trade_id || 0);
  var targetCharacterId = Number(payload.targetCharacterId || payload.target_character_id || 0);

  if (!tradeId) {
    sendError(dispatcher, state, requester.userId, 'TRADE_NO_ID', 'tradeId не передан.', payload);
    return;
  }

  if (!targetCharacterId) {
    sendError(dispatcher, state, requester.userId, 'TRADE_NO_TARGET', 'targetCharacterId не передан.', payload);
    return;
  }

  if (Number(requester.characterId || 0) === targetCharacterId) {
    sendError(dispatcher, state, requester.userId, 'TRADE_SELF', 'Нельзя обмениваться с самим собой.', payload);
    return;
  }

  var target = findPlayerByCharacterId(state, targetCharacterId);

  if (!target) {
    sendError(dispatcher, state, requester.userId, 'TRADE_TARGET_OFFLINE', 'Игрок для обмена не найден рядом или не в сети.', payload);
    return;
  }

  if (target.isDead || requester.isDead) {
    sendError(dispatcher, state, requester.userId, 'TRADE_DEAD', 'Нельзя обмениваться во время смерти.', payload);
    return;
  }

  var dx = Number(requester.x || 0) - Number(target.x || 0);
  var dy = Number(requester.y || 0) - Number(target.y || 0);
  var distance = Math.sqrt(dx * dx + dy * dy);
  var maxDistance = Number(payload.maxDistance || payload.max_distance || 128);

  if (distance > maxDistance) {
    sendError(dispatcher, state, requester.userId, 'TRADE_TOO_FAR', 'Игрок слишком далеко для обмена.', {
      tradeId: tradeId,
      targetCharacterId: targetCharacterId,
      distance: distance,
      maxDistance: maxDistance
    });
    return;
  }

  var targetPresence = state.presences[target.userId];

  if (!targetPresence) {
    sendError(dispatcher, state, requester.userId, 'TRADE_TARGET_NO_PRESENCE', 'Игрок для обмена не подключён к матчу.', payload);
    return;
  }

  broadcastJson(
    dispatcher,
    logger,
    OpCode.TradeInvite,
    {
      ok: true,
      type: 'trade_invite',
      tradeId: tradeId,
      trade_id: tradeId,
      mapId: state.mapId,
      requesterUserId: requester.userId,
      requester_user_id: requester.userId,
      requesterCharacterId: requester.characterId,
      requester_character_id: requester.characterId,
      requesterName: requester.name || requester.username || '',
      targetUserId: target.userId,
      target_user_id: target.userId,
      targetCharacterId: target.characterId,
      target_character_id: target.characterId,
      distance: distance
    },
    [targetPresence],
    null,
    true,
    'TradeInvite:target'
  );

  var requesterPresence = state.presences[requester.userId];
  if (requesterPresence) {
    broadcastJson(
      dispatcher,
      logger,
      OpCode.TradeInvite,
      {
        ok: true,
        type: 'trade_invite_sent',
        tradeId: tradeId,
        trade_id: tradeId,
        targetUserId: target.userId,
        target_user_id: target.userId,
        targetCharacterId: target.characterId,
        target_character_id: target.characterId,
        targetName: target.name || target.username || '',
        distance: distance
      },
      [requesterPresence],
      null,
      true,
      'TradeInvite:requester'
    );
  }
}

function matchLoop(ctx, logger, nk, dispatcher, tick, state, messages) {
  state.tick = tick;

  var presenceCount = Object.keys(state.presences).length;

  if (presenceCount === 0) {
    state.emptyTicks += 1;
    if (state.emptyTicks > 600) return null;
  } else {
    state.emptyTicks = 0;
  }

  for (var i = 0; i < messages.length; i++) {
    var msg = messages[i];
    var sender = messageSender(msg);
    var userId = presenceUserId(sender);

    if (!userId) continue;

    var player = state.players[userId];
    if (!player) continue;

    var payload = {};

    try {
      payload = JSON.parse(decodeData(messageData(msg)));
    } catch (e) {
      payload = {};
    }

    var opCode = messageOpCode(msg);

    if (opCode === OpCode.PlayerInput) {
      handlePlayerInput(ctx, logger, nk, state, player, payload);
      continue;
    }

    if (opCode === OpCode.UseSkill) {
      handleUseSkill(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.PickupDrop) {
      handlePickupDrop(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.GatherResource) {
      handleGatherResource(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.TogglePvp) {
      handleTogglePvp(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.PartySync) {
      handlePartySync(dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.CraftItem) {
      handleCraftItem(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.TradeInvite) {
      handleTradeInvite(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }

    if (opCode === OpCode.DropCreated) {
      handleExternalDropCreated(dispatcher, state, payload);
      continue;
    }
  }

  try {
    updateStatusEffects(ctx, logger, nk, dispatcher, state);
  } catch (e) {
    logger.error('updateStatusEffects failed: %s', (e && (e.stack || e.message)) || String(e));
  }

  try {
    updateDeadPlayers(ctx, logger, nk, dispatcher, state);
  } catch (e2) {
    logger.error('updateDeadPlayers failed: %s', (e2 && (e2.stack || e2.message)) || String(e2));
  }

  try {
    updateMobAi(ctx, logger, nk, dispatcher, state);
  } catch (e3) {
    logger.error('updateMobAi failed: %s', (e3 && (e3.stack || e3.message)) || String(e3));
  }

  try {
    updateResources(ctx, logger, nk, dispatcher, state);
  } catch (e4) {
    logger.error('updateResources failed: %s', (e4 && (e4.stack || e4.message)) || String(e4));
  }

  try {
    updateRifts(ctx, logger, nk, dispatcher, state);
  } catch (e5) {
    logger.error('updateRifts failed: %s', (e5 && (e5.stack || e5.message)) || String(e5));
  }
  var snapshotNow = Date.now();
  if (!state.nextDynamicSnapshotAt || snapshotNow >= state.nextDynamicSnapshotAt) {
    state.nextDynamicSnapshotAt = snapshotNow + WORLD_DYNAMIC_SNAPSHOT_INTERVAL_MS;
    broadcastWorldSnapshots(dispatcher, logger, state, false, null, false);
  }

  return { state: state };
}

function handlePlayerInput(ctx, logger, nk, state, player, payload) {
  if (player.isDead || player.respawnAt) return;

  var now = Date.now();

  if (hasControlEffect(player, 'stun') || hasControlEffect(player, 'root')) {
    player.lastInputAt = now;
    return;
  }

  var x = Number(payload.x);
  var y = Number(payload.y);

  if (!isFinite(x) || !isFinite(y)) return;

  // Клиент двигает персонажа визуально, но сервер ограничивает скорость.
  // Это нужно, чтобы slow/root/stun реально работали в authoritative world.
  var dt = Math.max(0.03, Math.min(0.25, (now - Number(player.lastInputAt || now)) / 1000));
  var basePlayerSpeed = state.riftRunId ? 210 : 240;
  var allowedSpeed = getEffectiveMoveSpeed(player, basePlayerSpeed);
  var maxStep = Math.max(16, allowedSpeed * dt + 10);
  var d = distance(player.x, player.y, x, y);

  if (d > maxStep) {
    var dx = x - player.x;
    var dy = y - player.y;
    player.x += dx / d * maxStep;
    player.y += dy / d * maxStep;
  } else {
    player.x = x;
    player.y = y;
  }

  player.lastInputAt = now;
  player.inputCount += 1;

  if (!state.debug) {
    state.debug = {
      playerInputCount: 0,
      lastInputLogAt: 0
    };
  }

  state.debug.playerInputCount += 1;

  if (
    payload.refreshCharacter &&
    !state.riftRunId &&
    (!player.nextCharacterRefreshAt || now >= player.nextCharacterRefreshAt)
  ) {
    player.nextCharacterRefreshAt = now + PLAYER_CHARACTER_REFRESH_INTERVAL_MS;
    refreshPlayerFromDjango(ctx, nk, logger, state, player);
  }
}

function broadcastPlayerAttackVisual(dispatcher, player, skill, skillCode, payload, logger) {
  if (!dispatcher || !player) return;

  var targetX = Number(payload.targetX || payload.target_x || payload.aimX || payload.aim_x || payload.x || player.x + 46);
  var targetY = Number(payload.targetY || payload.target_y || payload.aimY || payload.aim_y || payload.y || player.y);
  var directionAngle = Number(payload.directionAngle || payload.direction_angle || NaN);

  if (!isFinite(directionAngle)) {
    directionAngle = Math.atan2(targetY - player.y, targetX - player.x);
  }

  // Это только визуал. Урон/проверки PvP идут отдельно.
  broadcastJson(dispatcher, logger || null, OpCode.PvpAttackVisual, {
    casterUserId: player.userId,
    attackerUserId: player.userId,
    characterId: player.characterId,
    casterX: player.x,
    casterY: player.y,
    attackerX: player.x,
    attackerY: player.y,
    targetX: targetX,
    targetY: targetY,
    x: targetX,
    y: targetY,
    skillCode: skillCode,
    skill: serializeCompactSkill(skill),
    directionAngle: directionAngle,
    visualOnly: true,
    pvp: true
  }, null, null, true, 'PvpAttackVisual:local');
}


function handleUseSkill(ctx, logger, nk, dispatcher, state, player, payload) {
  if (player.isDead || player.hp <= 0) return;

  var skillCode = payload.skillCode || payload.skill_code || 'basic_attack';
  var targetMobId = payload.targetMobId || payload.target_mob_id || '';
  var targetUserId = payload.targetUserId || payload.target_user_id || '';

  // Контрольные эффекты блокируют любое заклинание/умение, включая базовую атаку.
  // Раньше stun/silence только лежали в effects, не мешая бить — теперь они реально работают.
  if (hasControlEffect(player, 'stun')) {
    sendErrorToPlayer(dispatcher, state, player, 'Вы оглушены и не можете действовать.', 'SKILL_STUNNED', {
      skillCode: skillCode,
      control: 'stun'
    });
    return;
  }

  // Silence запрещает только активные умения. Базовая атака остаётся доступной,
  // как это принято в MMO/MOBA. Иначе игрок вообще не может играть.
  if (skillCode !== 'basic_attack' && hasControlEffect(player, 'silence')) {
    sendErrorToPlayer(dispatcher, state, player, 'Вы под молчанием и не можете применять умения.', 'SKILL_SILENCED', {
      skillCode: skillCode,
      control: 'silence'
    });
    return;
  }
  if (isDebugLoggingEnabled(ctx)) {
    logger.info(
      'RIFT USE_SKILL start user=%s char=%s skill=%s targetMobId=%s playerX=%s playerY=%s mobs=%s payload=%s',
      player.userId,
      player.characterId,
      skillCode,
      targetMobId,
      player.x,
      player.y,
      Object.keys(state.mobs || {}).length,
      JSON.stringify(payload || {})
    );
  }
  var skill = getPlayerSkill(player, skillCode);
  var requestedSkillInstanceKey = String(
    payload.skillInstanceKey ||
    payload.skill_instance_key ||
    getSkillInstanceKey(payload.skill || null) ||
    ''
  );
  if (requestedSkillInstanceKey) {
    skill = getPlayerSkillByInstance(player, skillCode, requestedSkillInstanceKey);
  }

  // Если игрок надел оружие уже после входа в match, server snapshot может еще не знать
  // новые active_weapon_skills. Клиент передает skill целиком, а сервер принимает его
  // только если code совпадает с запрошенным skillCode.
  if (!skill && payload.skill) {
    var payloadSkill = normalizePlayerSkill(payload.skill, -1);
    var payloadSkillCode = getSkillCode(payloadSkill);
    if (payloadSkillCode === skillCode) {
      if (!ensurePlayerStatusSkillAvailable(ctx, logger, nk, state, player, payloadSkill)) {
        sendErrorToPlayer(dispatcher, state, player, 'Эффект навыка уже закончился.', 'SKILL_EXPIRED', {
          skillCode: skillCode
        });
        return;
      }

      skill = getPlayerSkillByInstance(player, skillCode, getSkillInstanceKey(payloadSkill)) || getPlayerSkill(player, skillCode) || payloadSkill;
      if (!getPlayerSkillByInstance(player, skillCode, getSkillInstanceKey(payloadSkill)) && !getPlayerSkill(player, skillCode)) {
        player.activeSkills = player.activeSkills || [];
        player.activeSkills.push(skill);
      }
    }
  }

  if (!skill) {
    refreshPlayerFromDjango(ctx, nk, logger, state, player);
    skill = requestedSkillInstanceKey
      ? getPlayerSkillByInstance(player, skillCode, requestedSkillInstanceKey)
      : getPlayerSkill(player, skillCode);
  }

  if (!skill) {
    sendErrorToPlayer(dispatcher, state, player, 'Навык не найден на сервере.', 'SKILL_NOT_FOUND', {
      skillCode: skillCode
    });
    return;
  }

  if (!ensurePlayerStatusSkillAvailable(ctx, logger, nk, state, player, skill)) {
    player.activeSkills = normalizePlayerSkills(player.activeSkills || []);
    sendErrorToPlayer(dispatcher, state, player, 'Эффект навыка уже закончился.', 'SKILL_EXPIRED', {
      skillCode: skillCode
    });
    return;
  }

  var now = Date.now();
  var cdKey = 'skill:' + skillCode;

  if (player.cooldowns[cdKey] && player.cooldowns[cdKey] > now) {
    sendPlayerSkillCooldown(dispatcher, state, player, skillCode, player.cooldowns[cdKey] - now);
    return;
  }

  var resourceType = getSkillResourceType(skill);
  var resourceCost = getSkillResourceCost(skill);

  if (resourceType === 'mana' && player.mana < resourceCost) {
    sendErrorToPlayer(dispatcher, state, player, 'Недостаточно маны.', 'NOT_ENOUGH_MANA', {
      skillCode: skillCode,
      mana: player.mana,
      cost: resourceCost
    });
    return;
  }
  if (resourceType === 'stamina' && player.stamina < resourceCost) {
    sendErrorToPlayer(dispatcher, state, player, 'Недостаточно выносливости.', 'NOT_ENOUGH_STAMINA', {
      skillCode: skillCode,
      stamina: player.stamina,
      cost: resourceCost
    });
    return;
  }
  if (resourceType === 'health' && player.hp <= resourceCost) {
    sendErrorToPlayer(dispatcher, state, player, 'Недостаточно здоровья.', 'NOT_ENOUGH_HEALTH', {
      skillCode: skillCode,
      hp: player.hp,
      cost: resourceCost
    });
    return;
  }

  // Не шлём чисто визуальный PvpAttackVisual до проверки цели.
  // Иначе клиент рисует анимацию навыка/взмаха при каждом UseSkill,
  // даже когда игрок нажал 1/2/3 или ЛКМ/ПКМ в пустоту.
  // Реальные попадания по мобам рисуются через SkillResult ниже,
  // а реальные PvP-попадания — через PvpAttackVisual внутри applyPlayerSkillToPvpTargets().

  var targetType = getSkillTargetType(skill);
  var isHeal = isHealingSkill(skill);
  var range = getSkillRange(skill, 72);
  if (range < 46) range = 46;

  var centerX = Number(payload.targetX || payload.target_x || payload.x || player.x);
  var centerY = Number(payload.targetY || payload.target_y || payload.y || player.y);
  var clientAimX = Number(payload.aimX || payload.aim_x || centerX);
  var clientAimY = Number(payload.aimY || payload.aim_y || centerY);
  var clientDirectionAngle = Number(payload.directionAngle || payload.direction_angle || NaN);

  if (!isFinite(clientDirectionAngle)) {
    clientDirectionAngle = Math.atan2(clientAimY - player.y, clientAimX - player.x);
  }

  var primaryMob = null;
  var pvpTargets = [];
  var preselectedAreaTargets = null;

  if (!isHeal) {
    if (targetType === 'enemy_area' || targetType === 'point') {
      var areaRadius = getSkillAreaRadius(skill, 96);
      pvpTargets = findPvpTargetsAroundPoint(state, player, centerX, centerY, areaRadius);
    } else if (targetUserId) {
      var targetPlayer = state.players[String(targetUserId)] || null;

      if (!targetPlayer || targetPlayer.isDead || targetPlayer.hp <= 0) {
        sendErrorToPlayer(dispatcher, state, player, 'PvP цель недоступна.', 'PVP_TARGET_UNAVAILABLE', {
          targetUserId: targetUserId
        });
        return;
      }

      if (!canPlayerAttackPlayer(state, player, targetPlayer)) {
        sendErrorToPlayer(dispatcher, state, player, 'PvP недоступно: PvP должно быть включено у обоих игроков.', 'PVP_DISABLED', {
          targetUserId: targetUserId,
          attackerPvpEnabled: Boolean(player.pvpEnabled || player.pvpForced),
          targetPvpEnabled: Boolean(targetPlayer.pvpEnabled || targetPlayer.pvpForced)
        });
        return;
      }

      centerX = targetPlayer.x;
      centerY = targetPlayer.y;

      var playerDistance = distance(player.x, player.y, centerX, centerY);
      if (playerDistance > range + 24) {
        sendErrorToPlayer(dispatcher, state, player, 'PvP цель слишком далеко.', 'PVP_TARGET_TOO_FAR', {
          distance: playerDistance,
          allowedDistance: range + 24
        });
        return;
      }

      pvpTargets = [targetPlayer];
    }
  }

  if (!isHeal && !pvpTargets.length) {
    var isPointSkill = targetType === 'enemy_area' || targetType === 'point';
    var centerDistance = distance(player.x, player.y, centerX, centerY);

    if (isPointSkill) {
      if (centerDistance > range + 40) {
        if (isDebugLoggingEnabled(ctx)) {
          logger.info(
            'RIFT USE_SKILL point too far skill=%s distance=%s allowed=%s',
            skillCode,
            centerDistance,
            range + 40
          );
        }
        sendErrorToPlayer(dispatcher, state, player, 'Цель слишком далеко.', 'SKILL_TARGET_TOO_FAR', {
          skillCode: skillCode,
          distance: centerDistance,
          allowedDistance: range + 40
        });
        return;
      }

      var pointRadius = getSkillAreaRadius(skill, 96);
      preselectedAreaTargets = findMobsAroundPoint(state, centerX, centerY, pointRadius, true);

      if (!preselectedAreaTargets.length && !pvpTargets.length) {
        if (isDebugLoggingEnabled(ctx)) {
          logger.info(
            'RIFT USE_SKILL no area target skill=%s centerX=%s centerY=%s radius=%s mobs=%s',
            skillCode,
            centerX,
            centerY,
            pointRadius,
            Object.keys(state.mobs || {}).join(',')
          );
        }
        sendErrorToPlayer(dispatcher, state, player, 'Нет цели для навыка.', 'NO_SKILL_TARGET', {
          skillCode: skillCode
        });
        return;
      }
    } else {
      primaryMob = targetMobId ? state.mobs[targetMobId] : null;

      if (!primaryMob || primaryMob.state === 'dead' || primaryMob.hp <= 0) {
        primaryMob = findClosestAliveMobToPoint(state, centerX, centerY, 64);
      }

      if (!primaryMob || primaryMob.state === 'dead' || primaryMob.hp <= 0) {
        var halfArcDegrees = Number(
          getSkillEffectJson(skill).half_arc_degrees ||
          getSkillEffectJson(skill).halfArcDegrees ||
          44
        );
        primaryMob = findAliveMobInAttackArc(state, player, clientDirectionAngle, range + 16, halfArcDegrees);
      }

      if (!primaryMob || primaryMob.state === 'dead' || primaryMob.hp <= 0) {
        primaryMob = findClosestMobToPlayer(state, player, Math.max(160, range + 40));
      }

      if (primaryMob) {
        centerX = primaryMob.x;
        centerY = primaryMob.y;
        centerDistance = distance(player.x, player.y, centerX, centerY);
      }

      if (!primaryMob || primaryMob.state === 'dead' || primaryMob.hp <= 0) {
        if (isDebugLoggingEnabled(ctx)) {
          logger.info(
            'RIFT USE_SKILL no target skill=%s targetMobId=%s mobs=%s',
            skillCode,
            targetMobId,
            Object.keys(state.mobs || {}).join(',')
          );
        }
        sendErrorToPlayer(dispatcher, state, player, 'Нет цели для навыка.', 'NO_SKILL_TARGET', {
          skillCode: skillCode
        });
        return;
      }
    }

    if (isDebugLoggingEnabled(ctx)) {
      logger.info(
        'RIFT USE_SKILL target skill=%s mob=%s mobHp=%s distance=%s range=%s allowed=%s',
        skillCode,
        primaryMob ? primaryMob.id : 'point',
        primaryMob ? primaryMob.hp : 0,
        centerDistance,
        range,
        range + 40
      );
    }

    if (!isPointSkill && centerDistance > range + 40) {
      if (isDebugLoggingEnabled(ctx)) {
        logger.info(
          'RIFT USE_SKILL too far skill=%s mob=%s distance=%s allowed=%s',
          skillCode,
          primaryMob.id,
          centerDistance,
          range + 40
        );
      }
      sendErrorToPlayer(dispatcher, state, player, 'Цель слишком далеко.', 'SKILL_TARGET_TOO_FAR', {
        skillCode: skillCode,
        distance: centerDistance,
        allowedDistance: range + 40
      });
      return;
    }
  }

  if (!isHeal && pvpTargets.length) {
    var pvpDistance = distance(player.x, player.y, centerX, centerY);
    if (targetType !== 'enemy_area' && targetType !== 'point' && pvpDistance > range + 24) {
      sendErrorToPlayer(dispatcher, state, player, 'PvP цель слишком далеко.', 'PVP_TARGET_TOO_FAR', {
        distance: pvpDistance,
        allowedDistance: range + 24
      });
      return;
    }
  }

  if (resourceCost > 0) {
    var costDelta = { hpDelta: 0, manaDelta: 0, staminaDelta: 0 };
    if (resourceType === 'mana') costDelta.manaDelta = -resourceCost;
    if (resourceType === 'stamina') costDelta.staminaDelta = -resourceCost;
    if (resourceType === 'health') costDelta.hpDelta = -resourceCost;

    var costResult = applyCharacterResourceDelta(ctx, nk, logger, player, costDelta, 'skill_cost', {
      skillCode: skillCode,
      resourceType: resourceType,
      resourceCost: resourceCost
    });

    if (!costResult) return;
  }

  player.cooldowns[cdKey] = now + getSkillCooldownMs(skill, 0.8);

  if (isHeal) {
    var healDone = applyPlayerHealing(ctx, nk, logger, dispatcher, state, player, skill, skillCode, centerX, centerY);
    if (!healDone) return;
    return;
  }

  if (pvpTargets.length) {
    applyPlayerSkillToPvpTargets(ctx, nk, logger, dispatcher, state, player, skill, skillCode, targetType, centerX, centerY, pvpTargets, Math.atan2(centerY - player.y, centerX - player.x));
    return;
  }

  var targets = [];

  if (targetType === 'enemy_area' || targetType === 'point') {
    var radius = getSkillAreaRadius(skill, 96);
    targets = preselectedAreaTargets || findMobsAroundPoint(state, centerX, centerY, radius, true);
  } else {
    targets = primaryMob ? [primaryMob] : [];
  }

  if (!targets.length) return;

  var onHitBundle = ensureFreshStatusEffectsOnHitForAttack(ctx, nk, logger, state, player, skill, skillCode, payload);
  skill = onHitBundle.skill;
  var statusEffectsOnHit = onHitBundle.specs;

  var hitResults = [];
  var killed = [];

  for (var i = 0; i < targets.length; i++) {
    var mob = targets[i];
    if (!mob || mob.state === 'dead' || mob.hp <= 0) continue;

    var damageResult = calculatePlayerSkillDamageResult(player, mob, skill);
    var shieldResult = damageResult.isDodged ? { damage: 0, absorbed: 0 } : absorbDamageWithShields(mob, damageResult.damage);
    damageResult.damage = shieldResult.damage;
    damageResult.absorbed = shieldResult.absorbed;
    var damage = damageResult.damage;
    if (isDebugLoggingEnabled(ctx)) {
      logger.info(
        'RIFT DAMAGE skill=%s mob=%s beforeHp=%s damage=%s dodged=%s',
        skillCode,
        mob.id,
        mob.hp,
        damage,
        damageResult.isDodged
      );
    }
    var appliedStatusEffects = [];

    if (!damageResult.isDodged) {
      mob.hp = Math.max(0, mob.hp - damage);
      mob.state = 'in_combat';
      mob.targetUserId = player.userId;
      var directAppliedStatusEffects = applySkillEffectsToTarget(mob, player, skill, { result: damageResult, targetType: targetType });
      var selectedAppliedStatusEffects = applySelectedStatusEffectsToTarget(mob, player, statusEffectsOnHit, skillCode);
      appliedStatusEffects = directAppliedStatusEffects.concat(selectedAppliedStatusEffects);
      if (appliedStatusEffects.length) {
        refreshMobResourceCapsFromEffects(mob, false);
      }
    }

    var result = {
      attackerUserId: player.userId,
      characterId: player.characterId,
      skillCode: skillCode,
      mobId: mob.id,
      targetMobId: mob.id,
      x: mob.x,
      y: mob.y,
      targetX: mob.x,
      targetY: mob.y,
      damage: damage,
      mobHp: mob.hp,
      mobMaxHp: mob.maxHp,
      isArea: targetType === 'enemy_area' || targetType === 'point',
      damageType: damageResult.damageType,
      rawDamage: damageResult.rawDamage,
      defenseUsed: damageResult.defenseUsed,
      resistancePercent: damageResult.resistancePercent,
      isCrit: damageResult.isCrit,
      isDodged: damageResult.isDodged,
      isBlocked: Boolean(damageResult.isBlocked),
      blockAmount: Number(damageResult.blockAmount || 0),
      absorbed: Number(damageResult.absorbed || 0),
      effects: appliedStatusEffects || [],
      applied_status_effects: appliedStatusEffects || [],
      appliedStatusEffects: appliedStatusEffects || []
    };

    state.actions.push(result);
    if (state.actions.length > 60) state.actions.shift();

    hitResults.push(result);
    broadcastJson(dispatcher, logger, OpCode.MobHit, result, null, null, true, 'MobHit:player-skill');

    if (mob.hp <= 0) {
      killed.push(mob);
    }
  }

  var visualTarget = hitResults.length ? hitResults[0] : null;
  var visualTargetX = visualTarget ? Number(visualTarget.targetX || visualTarget.x || centerX) : centerX;
  var visualTargetY = visualTarget ? Number(visualTarget.targetY || visualTarget.y || centerY) : centerY;
  if (!isFinite(visualTargetX)) visualTargetX = centerX;
  if (!isFinite(visualTargetY)) visualTargetY = centerY;

  broadcastJson(dispatcher, logger, OpCode.SkillResult, {
    casterUserId: player.userId,
    characterId: player.characterId,
    skillCode: skillCode,
    resultType: 'damage',
    targetType: targetType,
    casterX: player.x,
    casterY: player.y,
    targetMobId: visualTarget ? String(visualTarget.mobId || visualTarget.targetMobId || '') : (primaryMob ? primaryMob.id : ''),
    targetX: visualTargetX,
    targetY: visualTargetY,
    centerX: visualTargetX,
    centerY: visualTargetY,
    directionAngle: Math.atan2(visualTargetY - player.y, visualTargetX - player.x),
    skill: serializeCompactSkill(skill),
    radius: (targetType === 'enemy_area' || targetType === 'point') ? getSkillAreaRadius(skill, 96) : 0,
    hits: hitResults
  }, null, null, true, 'SkillResult:player-damage');

  for (var k = 0; k < killed.length; k++) {
    killMob(ctx, logger, nk, dispatcher, state, player, killed[k]);
  }
}


function handleTogglePvp(ctx, logger, nk, dispatcher, state, player, payload) {
  if (!player || player.isDead || player.hp <= 0) return;

  refreshLocalPvpTimers(player);

  var enabled = Boolean(payload && payload.enabled);

  if (!enabled && isPvpCombatLocked(player)) {
    var seconds = Math.max(1, Math.ceil((Number(player.pvpCombatLockUntil || 0) - Date.now()) / 1000));
    sendErrorToPlayer(dispatcher, state, player, 'Нельзя выйти из PvP сразу после боя. Подожди ' + seconds + ' сек.', 'PVP_COMBAT_LOCK', {
      combatLockSeconds: seconds
    });
    broadcastPvpState(dispatcher, player);
    return;
  }

  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/pvp-toggle/', {
      characterId: player.characterId,
      enabled: enabled,
      mapId: state.mapId,
      x: player.x,
      y: player.y
    });

    applyPvpPayloadToPlayers(player, player, {
      attacker: response.nakama || response.attacker || null,
      target: response.nakama || response.target || null
    });

    if (response.nakama && response.nakama.pvpEnabled != null) {
      player.pvpEnabled = Boolean(response.nakama.pvpEnabled);
    }
  } catch (e) {
    logger.error('pvp-toggle Django callback failed: %s', e.message || String(e));

    sendErrorToPlayer(dispatcher, state, player, 'Сейчас нельзя изменить PvP: ' + (e.message || String(e)), 'PVP_TOGGLE_REJECTED', {
      enabled: enabled
    });
    broadcastPvpState(dispatcher, player);
    return;
  }

  player.pvpUpdatedAt = Date.now();
  broadcastPvpState(dispatcher, player);
}

function canPlayerAttackPlayer(state, attacker, target) {
  if (!attacker || !target) return false;
  if (attacker.userId === target.userId) return false;
  if (attacker.isDead || attacker.hp <= 0) return false;
  if (target.isDead || target.hp <= 0) return false;
  if (playersInSameParty(attacker, target)) return false;

  // Кривой дорожки больше нет:
  // обычный PvP проходит только если PvP включено/принудительно у обоих игроков.
  return Boolean(attacker.pvpEnabled || attacker.pvpForced) && Boolean(target.pvpEnabled || target.pvpForced);
}

function findPvpTargetsAroundPoint(state, attacker, x, y, radius) {
  var result = [];

  for (var userId in state.players) {
    var target = state.players[userId];

    if (!canPlayerAttackPlayer(state, attacker, target)) continue;
    if (distance(x, y, target.x, target.y) <= radius) {
      result.push(target);
    }
  }

  return result;
}

function setLocalPvpCombatLock(player, seconds) {
  if (!player) return;

  // Важно: 0 должен СБРАСЫВАТЬ combat-lock.
  // Старый код использовал seconds || 30, поэтому при combatLockSeconds: 0
  // снова ставил 30 секунд и игрок не мог выйти из PvP бесконечно.
  var value = Number(seconds);

  if (!isFinite(value) || value <= 0) {
    player.pvpCombatLockUntil = 0;
    return;
  }

  var until = Date.now() + value * 1000;
  if (!player.pvpCombatLockUntil || player.pvpCombatLockUntil < until) {
    player.pvpCombatLockUntil = until;
  }
}

function setLocalPvpDisablePending(player, seconds) {
  if (!player) return;

  var value = Number(seconds);

  if (!isFinite(value) || value <= 0) {
    player.pvpDisablePendingUntil = 0;
    return;
  }

  player.pvpDisablePendingUntil = Date.now() + value * 1000;
}

function refreshLocalPvpTimers(player) {
  if (!player) return;

  var now = Date.now();

  if (player.pvpCombatLockUntil && Number(player.pvpCombatLockUntil || 0) <= now) {
    player.pvpCombatLockUntil = 0;
  }

  if (player.pvpDisablePendingUntil && Number(player.pvpDisablePendingUntil || 0) <= now) {
    player.pvpDisablePendingUntil = 0;

    if (!player.pvpForced) {
      player.pvpEnabled = false;
    }
  }
}

function isPvpCombatLocked(player) {
  if (!player || !player.pvpCombatLockUntil) return false;

  if (Number(player.pvpCombatLockUntil || 0) <= Date.now()) {
    player.pvpCombatLockUntil = 0;
    return false;
  }

  return true;
}

function broadcastPvpState(dispatcher, player) {
  if (!player) return;

  refreshLocalPvpTimers(player);

  broadcastJson(dispatcher, null, OpCode.PvpState, {
    userId: player.userId,
    characterId: player.characterId,
    pvpEnabled: Boolean(player.pvpEnabled),
    pvpForced: Boolean(player.pvpForced),
    pvpCriminal: Boolean(player.pvpCriminal),
    pvpKills: Number(player.pvpKills || 0),
    pvpDeaths: Number(player.pvpDeaths || 0),
    disablePendingUntil: Number(player.pvpDisablePendingUntil || 0),
    disablePendingSeconds: player.pvpDisablePendingUntil ? Math.max(0, Math.ceil((Number(player.pvpDisablePendingUntil || 0) - Date.now()) / 1000)) : 0,
    combatLockUntil: Number(player.pvpCombatLockUntil || 0),
    combatLockSeconds: player.pvpCombatLockUntil ? Math.max(0, Math.ceil((Number(player.pvpCombatLockUntil || 0) - Date.now()) / 1000)) : 0
  }, null, null, true, 'PvpState');
}

function parseIsoOrMs(value) {
  if (value == null || value === '') return 0;
  if (typeof value === 'number') return value;

  var asNumber = Number(value);
  if (isFinite(asNumber) && asNumber > 0) return asNumber;

  var parsed = Date.parse(String(value));
  return isNaN(parsed) ? 0 : parsed;
}

function applyPvpCompactPayloadToPlayer(player, payload) {
  if (!player || !payload) return;

  if (payload.pvpKills != null) player.pvpKills = Number(payload.pvpKills || 0);
  if (payload.pvp_kills != null) player.pvpKills = Number(payload.pvp_kills || 0);

  if (payload.pvpDeaths != null) player.pvpDeaths = Number(payload.pvpDeaths || 0);
  if (payload.pvp_deaths != null) player.pvpDeaths = Number(payload.pvp_deaths || 0);
  if (payload.deaths != null) player.pvpDeaths = Number(payload.deaths || 0);


  if (payload.enabled != null) player.pvpEnabled = Boolean(payload.enabled);
  if (payload.effectiveEnabled != null) player.pvpEnabled = Boolean(payload.effectiveEnabled);
  if (payload.pvpEnabled != null) player.pvpEnabled = Boolean(payload.pvpEnabled);
  if (payload.pvpRawEnabled != null && payload.effectiveEnabled == null && payload.pvpEnabled == null) {
    player.pvpEnabled = Boolean(payload.pvpRawEnabled);
  }

  if (payload.pvpCriminal != null) player.pvpCriminal = Boolean(payload.pvpCriminal);
  if (payload.pvp_criminal != null) player.pvpCriminal = Boolean(payload.pvp_criminal);
  if (payload.isOutlaw != null) player.pvpCriminal = Boolean(payload.isOutlaw);
  if (payload.criminalScore != null) player.pvpCriminal = Number(payload.criminalScore || 0) > 0;

  if (payload.pvpForced != null) player.pvpForced = Boolean(payload.pvpForced);
  if (payload.pvp_forced != null) player.pvpForced = Boolean(payload.pvp_forced);

  if (Object.prototype.hasOwnProperty.call(payload, 'disablePendingSeconds')) {
    setLocalPvpDisablePending(player, Number(payload.disablePendingSeconds || 0));
  } else if (Object.prototype.hasOwnProperty.call(payload, 'disablePendingUntil')) {
    player.pvpDisablePendingUntil = payload.disablePendingUntil ? parseIsoOrMs(payload.disablePendingUntil) : 0;
  }

  if (Object.prototype.hasOwnProperty.call(payload, 'combatLockSeconds')) {
    setLocalPvpCombatLock(player, Number(payload.combatLockSeconds || 0));
  } else if (Object.prototype.hasOwnProperty.call(payload, 'combatLockUntil')) {
    player.pvpCombatLockUntil = payload.combatLockUntil ? parseIsoOrMs(payload.combatLockUntil) : 0;
  }

  refreshLocalPvpTimers(player);
}

function applyPvpPayloadToPlayers(attacker, target, response) {
  if (!response) return;

  var attackerPayload =
    response.attacker ||
    response.killer ||
    response.killerCharacter ||
    response.attackerCharacter ||
    (response.killerPvp && response.killerPvp.profile ? response.killerPvp.profile : null) ||
    (response.attackerPvp && response.attackerPvp.profile ? response.attackerPvp.profile : null) ||
    null;

  var targetPayload =
    response.target ||
    response.victim ||
    response.victimCharacter ||
    response.targetCharacter ||
    (response.victimPvp && response.victimPvp.profile ? response.victimPvp.profile : null) ||
    (response.targetPvp && response.targetPvp.profile ? response.targetPvp.profile : null) ||
    null;

  applyPvpCompactPayloadToPlayer(attacker, attackerPayload);
  applyPvpCompactPayloadToPlayer(target, targetPayload);
}


function notifyPvpKillToDjango(ctx, nk, logger, state, attacker, target, skillCode, damage, damageResult) {
  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/pvp-kill/', {
      matchId: state.matchId || ('dynamic_world:' + state.mapId),
      mapId: state.mapId,

      attackerUserId: attacker.userId,
      attackerCharacterId: attacker.characterId,
      attackerName: attacker.name || attacker.username || '',

      targetUserId: target.userId,
      targetCharacterId: target.characterId,
      targetName: target.name || target.username || '',

      x: target.x,
      y: target.y,
      source: 'nakama',

      skillCode: skillCode,
      damage: Number(damage || 0),
      damageType: damageResult ? damageResult.damageType : 'physical',
      isCrit: Boolean(damageResult && damageResult.isCrit),
      isDodged: Boolean(damageResult && damageResult.isDodged),
      isBlocked: Boolean(damageResult && damageResult.isBlocked),
      absorbed: Number((damageResult && damageResult.absorbed) || 0),

      attacker: {
        hp: attacker.hp,
        maxHp: attacker.maxHp,
        mana: attacker.mana,
        maxMana: attacker.maxMana,
        stamina: attacker.stamina,
        maxStamina: attacker.maxStamina,
        pvpKills: Number(attacker.pvpKills || 0),
        pvpDeaths: Number(attacker.pvpDeaths || 0)
      },

      target: {
        hp: target.hp,
        maxHp: target.maxHp,
        mana: target.mana,
        maxMana: target.maxMana,
        stamina: target.stamina,
        maxStamina: target.maxStamina,
        pvpKills: Number(target.pvpKills || 0),
        pvpDeaths: Number(target.pvpDeaths || 0)
      }
    });

    applyPvpPayloadToPlayers(attacker, target, response);
    return response;
  } catch (e) {
    logger.error('pvp-kill Django callback failed: %s', e.message || String(e));
    return null;
  }
}


function notifyPvpCombatLockToDjango(ctx, nk, logger, state, attacker, target, skillCode, damage, damageResult) {
  setLocalPvpCombatLock(attacker, 30);
  setLocalPvpCombatLock(target, 30);

  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/pvp-combat-lock/', {
      mapId: state.mapId,
      attackerUserId: attacker.userId,
      attackerCharacterId: attacker.characterId,
      targetUserId: target.userId,
      targetCharacterId: target.characterId,
      x: target.x,
      y: target.y,
      source: 'nakama',
      skillCode: skillCode,
      damage: Number(damage || 0),
      damageType: damageResult ? damageResult.damageType : 'physical'
    });

    applyPvpPayloadToPlayers(attacker, target, response);
    return response;
  } catch (e) {
    logger.error('pvp-combat-lock Django callback failed: %s', e.message || String(e));
    return null;
  }
}

function applyPlayerSkillToPvpTargets(ctx, nk, logger, dispatcher, state, attacker, skill, skillCode, targetType, centerX, centerY, targets, directionAngle) {
  var hitResults = [];

  for (var i = 0; i < targets.length; i++) {
    var target = targets[i];

    if (!canPlayerAttackPlayer(state, attacker, target)) continue;

    var damageResult = calculateCombatDamage(attacker, target, skill, { defaultPower: 1 });
    var shieldResult = damageResult.isDodged ? { damage: 0, absorbed: 0 } : absorbDamageWithShields(target, damageResult.damage);
    damageResult.damage = shieldResult.damage;
    damageResult.absorbed = shieldResult.absorbed;

    var damage = Math.max(0, Math.floor(Number(damageResult.damage || 0)));
    var djangoResponse = null;
    var statusEffectsToPersist = [];
    var appliedStatusEffects = [];
    var persistedStatusEffects = [];

    if (!damageResult.isDodged) {
      var directAppliedStatusEffects = applySkillEffectsToTarget(target, attacker, skill, { result: damageResult, targetType: targetType, pvp: true });
      var attackerOnHitBundle = ensureFreshStatusEffectsOnHitForAttack(ctx, nk, logger, state, attacker, skill, skillCode, { skill: skill });
      statusEffectsToPersist = attackerOnHitBundle.specs;
      appliedStatusEffects = applySelectedStatusEffectsToTarget(target, attacker, statusEffectsToPersist, skillCode);
      if (directAppliedStatusEffects.length) {
        for (var directIndex = 0; directIndex < directAppliedStatusEffects.length; directIndex++) {
          appliedStatusEffects.push(directAppliedStatusEffects[directIndex]);
        }
      }
      persistedStatusEffects = buildAppliedStatusEffectPersistSpecs(statusEffectsToPersist, appliedStatusEffects);
    }

    if (!damageResult.isDodged && (damage > 0 || persistedStatusEffects.length)) {
      var resourcePayload = {
        attackerUserId: attacker.userId,
        attackerCharacterId: attacker.characterId,
        targetUserId: target.userId,
        targetCharacterId: target.characterId,
        skillCode: skillCode,
        damage: damage,
        damageType: damageResult.damageType,
        isCrit: Boolean(damageResult.isCrit),
        isDodged: Boolean(damageResult.isDodged),
        mapId: state.mapId
      };

      if (persistedStatusEffects.length) {
        resourcePayload.status_effects_on_hit = persistedStatusEffects;
        resourcePayload.statusEffectsOnHit = persistedStatusEffects;
        resourcePayload.applied_status_effects = appliedStatusEffects;
        resourcePayload.appliedStatusEffects = appliedStatusEffects;
      }

      djangoResponse = applyCharacterResourceDelta(ctx, nk, logger, target, {
        hpDelta: -damage
      }, 'pvp_hit', resourcePayload);

      if (!djangoResponse) continue;
    }

    var result = {
      attackerUserId: attacker.userId,
      attackerCharacterId: attacker.characterId,
      attackerX: attacker.x,
      attackerY: attacker.y,
      casterX: attacker.x,
      casterY: attacker.y,
      directionAngle: Math.atan2(target.y - attacker.y, target.x - attacker.x),
      targetUserId: target.userId,
      characterId: target.characterId,
      targetCharacterId: target.characterId,
      targetX: target.x,
      targetY: target.y,
      x: target.x,
      y: target.y,
      skillCode: skillCode,
      skill: serializeCompactSkill(skill),
      damage: damage,
      hp: target.hp,
      maxHp: target.maxHp,
      stats: serializePlayerResources(target),
      character: null,
      isArea: targetType === 'enemy_area' || targetType === 'point',
      damageType: damageResult.damageType,
      rawDamage: damageResult.rawDamage,
      defenseUsed: damageResult.defenseUsed,
      resistancePercent: damageResult.resistancePercent,
      isCrit: Boolean(damageResult.isCrit),
      isDodged: Boolean(damageResult.isDodged),
      isBlocked: Boolean(damageResult.isBlocked),
      blockAmount: Number(damageResult.blockAmount || 0),
      absorbed: Number(damageResult.absorbed || 0),
      pvp: true
    };

    hitResults.push(result);

    broadcastJson(dispatcher, logger, OpCode.PvpAttackVisual, {
      casterUserId: attacker.userId,
      attackerUserId: attacker.userId,
      characterId: attacker.characterId,
      casterX: attacker.x,
      casterY: attacker.y,
      attackerX: attacker.x,
      attackerY: attacker.y,
      targetUserId: target.userId,
      targetCharacterId: target.characterId,
      targetX: target.x,
      targetY: target.y,
      x: target.x,
      y: target.y,
      skillCode: skillCode,
      skill: serializeCompactSkill(skill),
      directionAngle: Math.atan2(target.y - attacker.y, target.x - attacker.x),
      damage: damage,
      pvp: true
    }, null, null, true, 'PvpAttackVisual:hit');

    broadcastJson(dispatcher, logger, OpCode.PlayerHit, result, null, null, true, 'PlayerHit:pvp');

    notifyPvpCombatLockToDjango(ctx, nk, logger, state, attacker, target, skillCode, damage, damageResult);
    broadcastPvpState(dispatcher, attacker);
    broadcastPvpState(dispatcher, target);

    if (target.hp <= 0) {
      attacker.pvpKills = Number(attacker.pvpKills || 0) + 1;
      target.pvpDeaths = Number(target.pvpDeaths || 0) + 1;

      notifyPvpKillToDjango(ctx, nk, logger, state, attacker, target, skillCode, damage, damageResult);

      broadcastPvpState(dispatcher, attacker);
      broadcastPvpState(dispatcher, target);

      markPlayerDead(dispatcher, state, target, {
        pvp: true,
        killerUserId: attacker.userId,
        killerCharacterId: attacker.characterId,
        skillCode: skillCode,
        damage: damage,
        damageType: damageResult.damageType
      });
    }
  }

  if (!hitResults.length) return false;

  var firstHit = hitResults.length ? hitResults[0] : null;
  var targetX = firstHit ? Number(firstHit.targetX || firstHit.x || centerX) : centerX;
  var targetY = firstHit ? Number(firstHit.targetY || firstHit.y || centerY) : centerY;

  broadcastJson(dispatcher, logger, OpCode.SkillResult, {
    casterUserId: attacker.userId,
    characterId: attacker.characterId,
    skillCode: skillCode,
    resultType: 'pvp_damage',
    targetType: targetType,
    casterX: attacker.x,
    casterY: attacker.y,
    targetX: targetX,
    targetY: targetY,
    centerX: targetX,
    centerY: targetY,
    directionAngle: isFinite(Number(directionAngle)) ? Number(directionAngle) : Math.atan2(targetY - attacker.y, targetX - attacker.x),
    skill: serializeCompactSkill(skill),
    radius: (targetType === 'enemy_area' || targetType === 'point') ? getSkillAreaRadius(skill, 96) : 0,
    hits: hitResults,
    pvp: true
  }, null, null, true, 'SkillResult:pvp-damage');

  return true;
}


function getPlayerSkill(player, skillCode) {
  if (skillCode === 'basic_attack') {
    var profile = player.basicAttackProfile || {};
    var effectJson = getSkillEffectJson(profile);
    var range = Number(profile.range_pixels != null ? profile.range_pixels : (profile.rangePixels != null ? profile.rangePixels : 46));
    if (!isFinite(range) || range <= 0) range = 46;
    var animationKey = String(profile.animation_key || profile.animationKey || 'attack_unarmed');
    var attackShape = String(profile.attack_shape || profile.attackShape || effectJson.attack_shape || effectJson.attackShape || 'arc');
    var areaRadius = Number(
      profile.area_radius_pixels ||
      profile.areaRadiusPixels ||
      effectJson.area_radius_pixels ||
      effectJson.areaRadiusPixels ||
      effectJson.radius_pixels ||
      effectJson.radiusPixels ||
      0
    );
    if (!isFinite(areaRadius) || areaRadius < 0) areaRadius = 0;
    var projectileSpeed = Number(
      profile.projectile_speed_pixels ||
      profile.projectileSpeedPixels ||
      effectJson.projectile_speed_pixels ||
      effectJson.projectileSpeedPixels ||
      0
    );
    if (!isFinite(projectileSpeed) || projectileSpeed < 0) projectileSpeed = 0;
    var projectileSize = Number(
      profile.projectile_size_pixels ||
      profile.projectileSizePixels ||
      effectJson.projectile_size_pixels ||
      effectJson.projectileSizePixels ||
      0
    );
    if (!isFinite(projectileSize) || projectileSize < 0) projectileSize = 0;
    var attackEffect = {};
    for (var attackEffectKey in effectJson) attackEffect[attackEffectKey] = effectJson[attackEffectKey];
    attackEffect.attack_shape = attackShape;
    attackEffect.attackShape = attackShape;
    attackEffect.area_radius_pixels = areaRadius;
    attackEffect.areaRadiusPixels = areaRadius;
    attackEffect.radius_pixels = areaRadius;
    attackEffect.radiusPixels = areaRadius;
    attackEffect.half_arc_degrees = effectJson.half_arc_degrees || effectJson.halfArcDegrees || 36;
    attackEffect.halfArcDegrees = effectJson.halfArcDegrees || effectJson.half_arc_degrees || 36;
    attackEffect.scaling_multiplier = effectJson.scaling_multiplier || effectJson.scalingMultiplier || profile.scaling_multiplier || profile.scalingMultiplier || 0.7;
    attackEffect.scalingMultiplier = effectJson.scalingMultiplier || effectJson.scaling_multiplier || profile.scalingMultiplier || profile.scaling_multiplier || 0.7;
    attackEffect.projectile_speed_pixels = projectileSpeed;
    attackEffect.projectileSpeedPixels = projectileSpeed;
    attackEffect.projectile_size_pixels = projectileSize;
    attackEffect.projectileSizePixels = projectileSize;
    attackEffect.is_ranged = Boolean(profile.is_ranged || profile.isRanged || effectJson.is_ranged || effectJson.isRanged || attackShape === 'projectile');
    attackEffect.isRanged = attackEffect.is_ranged;

    var profileStatusEffects = profile.status_effects_on_hit || profile.statusEffectsOnHit || [];
    if (!Array.isArray(profileStatusEffects)) profileStatusEffects = profileStatusEffects ? [profileStatusEffects] : [];
    var basicStatusEffects = player.basicAttackStatusEffectsOnHit || player.basic_attack_status_effects_on_hit || [];
    if (!Array.isArray(basicStatusEffects)) basicStatusEffects = basicStatusEffects ? [basicStatusEffects] : [];
    var existingStatusEffects = attackEffect.status_effects_on_hit || attackEffect.statusEffectsOnHit || [];
    if (!Array.isArray(existingStatusEffects)) existingStatusEffects = existingStatusEffects ? [existingStatusEffects] : [];
    attackEffect.status_effects_on_hit = mergeStatusEffectSpecLists(existingStatusEffects, profileStatusEffects, basicStatusEffects);
    attackEffect.statusEffectsOnHit = attackEffect.status_effects_on_hit;

    return {
      skill_code: 'basic_attack',
      skillCode: 'basic_attack',
      code: 'basic_attack',
      skill_title: profile.skill_title || profile.skillTitle || profile.title || 'Обычная атака',
      skillTitle: profile.skillTitle || profile.skill_title || profile.title || 'Обычная атака',
      title: profile.title || profile.skill_title || profile.skillTitle || 'Обычная атака',
      description: profile.description || '',
      damage_type: profile.damage_type || profile.damageType || 'physical',
      damageType: profile.damageType || profile.damage_type || 'physical',
      target_type: profile.target_type || profile.targetType || (attackShape === 'area' ? 'enemy_area' : 'enemy_single'),
      targetType: profile.targetType || profile.target_type || (attackShape === 'area' ? 'enemy_area' : 'enemy_single'),
      scaling_stat: profile.scaling_stat || profile.scalingStat || 'attack_power',
      scalingStat: profile.scalingStat || profile.scaling_stat || 'attack_power',
      power: Math.max(1, Number(profile.power || Math.floor(Number((player.stats && player.stats.attack_power) || 1) * 0.35))),
      resource_type: 'none',
      resourceType: 'none',
      resource_cost: 0,
      resourceCost: 0,
      cooldown_seconds: Number(profile.cooldown_seconds || profile.cooldownSeconds || 0.8),
      cooldownSeconds: Number(profile.cooldownSeconds || profile.cooldown_seconds || 0.8),
      cast_time_seconds: 0,
      castTimeSeconds: 0,
      range_pixels: range,
      rangePixels: range,
      area_radius_pixels: areaRadius,
      areaRadiusPixels: areaRadius,
      projectile_speed_pixels: projectileSpeed,
      projectileSpeedPixels: projectileSpeed,
      projectile_size_pixels: projectileSize,
      projectileSizePixels: projectileSize,
      effect_json: attackEffect,
      effectJson: attackEffect,
      status_effects_on_hit: attackEffect.status_effects_on_hit || attackEffect.statusEffectsOnHit || [],
      statusEffectsOnHit: attackEffect.statusEffectsOnHit || attackEffect.status_effects_on_hit || [],
      damage_preview: profile.damage_preview || profile.damagePreview || null,
      damagePreview: profile.damagePreview || profile.damage_preview || null,
      icon: '',
      animation_key: animationKey,
      animationKey: animationKey,
      weapon_type: profile.weapon_type || profile.weaponType || '',
      weaponType: profile.weaponType || profile.weapon_type || '',
      weapon_code: profile.weapon_code || profile.weaponCode || '',
      weaponCode: profile.weaponCode || profile.weapon_code || '',
      weapon_title: profile.weapon_title || profile.weaponTitle || '',
      weaponTitle: profile.weaponTitle || profile.weapon_title || '',
      is_ranged: attackEffect.is_ranged,
      isRanged: attackEffect.is_ranged
    };
  }

  return getPlayerSkillByInstance(player, skillCode, '');
}

function getSkillInstanceKey(skill) {
  if (!skill) return '';
  return String(skill.skill_instance_key || skill.skillInstanceKey || skill.instance_key || skill.instanceKey || '');
}

function getPlayerSkillByInstance(player, skillCode, instanceKey) {
  if (skillCode === 'basic_attack') {
    return getPlayerSkill(player, skillCode);
  }

  var requestedInstanceKey = String(instanceKey || '');
  var nextSkills = [];
  var matchedSkill = null;
  var fallbackSkill = null;

  for (var i = 0; i < (player.activeSkills || []).length; i++) {
    var skill = normalizePlayerSkill(player.activeSkills[i], i);
    if (!getSkillCode(skill)) continue;
    if (isStatusEffectSkill(skill)) {
      if (!playerHasStatusEffectForSkill(player, skill)) continue;
    } else if (isExpiredStatusSkill(skill)) {
      continue;
    }

    nextSkills.push(skill);
    if (getSkillCode(skill) === skillCode) {
      if (!fallbackSkill) fallbackSkill = skill;
      if (requestedInstanceKey && getSkillInstanceKey(skill) === requestedInstanceKey && !matchedSkill) {
        matchedSkill = skill;
      }
    }
  }

  player.activeSkills = nextSkills;
  return matchedSkill || (!requestedInstanceKey ? fallbackSkill : null);
}

function normalizePlayerSkills(skills) {
  var result = [];

  for (var i = 0; i < (skills || []).length; i++) {
    var normalized = normalizePlayerSkill(skills[i], i);
    if (getSkillCode(normalized) && !isExpiredStatusSkill(normalized)) result.push(normalized);
  }

  return result;
}

function normalizePlayerSkill(item, index) {
  item = item || {};
  var nested = item.skill || item.weapon_skill || item.weaponSkill || item.active_skill || item.activeSkill || null;
  var source = nested || item;
  var normalized = {};

  for (var key in source) normalized[key] = source[key];

  var wrapperKeys = [
    'source',
    'status_effect_code',
    'statusEffectCode',
    'status_effect_title',
    'statusEffectTitle',
    'status_effect_level',
    'statusEffectLevel',
    'status_effect_id',
    'statusEffectId',
    'status_effect_expires_at',
    'statusEffectExpiresAt',
    'status_effect_remaining_ms',
    'statusEffectRemainingMs',
    'skill_instance_key',
    'skillInstanceKey'
  ];

  for (var w = 0; w < wrapperKeys.length; w++) {
    var wrapperKey = wrapperKeys[w];
    if (normalized[wrapperKey] == null && item[wrapperKey] != null) {
      normalized[wrapperKey] = item[wrapperKey];
    }
  }

  normalized.skill_code = normalized.skill_code ||
    normalized.skillCode ||
    normalized.code ||
    item.skill_code ||
    item.skillCode ||
    item.code ||
    item.weapon_skill_code ||
    item.weaponSkillCode ||
    '';

  normalized.skillCode = normalized.skillCode || normalized.skill_code;
  normalized.code = normalized.code || normalized.skill_code;
  normalized.skill_instance_key = normalized.skill_instance_key || normalized.skillInstanceKey || item.skill_instance_key || item.skillInstanceKey || '';
  normalized.skillInstanceKey = normalized.skillInstanceKey || normalized.skill_instance_key;
  normalized.skill_title = normalized.skill_title || normalized.skillTitle || normalized.title || item.skill_title || item.skillTitle || item.title || normalized.skill_code;
  normalized.title = normalized.title || normalized.skill_title;
  normalized.slot_number = Number(
    item.slot_number ||
    item.slotNumber ||
    item.slot ||
    normalized.slot_number ||
    normalized.slotNumber ||
    index + 1
  );

  if (item.cooldown_override_seconds != null) normalized.cooldown_seconds = item.cooldown_override_seconds;
  if (item.cooldownOverrideSeconds != null) normalized.cooldown_seconds = item.cooldownOverrideSeconds;
  if (item.resource_cost_override != null) normalized.resource_cost = item.resource_cost_override;
  if (item.resourceCostOverride != null) normalized.resource_cost = item.resourceCostOverride;

  if (normalized.status_effect_expires_at == null && item.expires_at != null) normalized.status_effect_expires_at = item.expires_at;
  if (normalized.statusEffectExpiresAt == null && item.expiresAt != null) normalized.statusEffectExpiresAt = item.expiresAt;
  if (normalized.status_effect_remaining_ms == null && item.remaining_ms != null) normalized.status_effect_remaining_ms = item.remaining_ms;
  if (normalized.statusEffectRemainingMs == null && item.remainingMs != null) normalized.statusEffectRemainingMs = item.remainingMs;

  if (
    isStatusEffectSkill(normalized) &&
    !normalized.status_effect_expires_at &&
    !normalized.statusEffectExpiresAt
  ) {
    var remainingValue = firstPresentStatusValue(normalized, ['status_effect_remaining_ms', 'statusEffectRemainingMs']);

    if (remainingValue !== null) {
      var remainingMs = Number(remainingValue);
      if (!isFinite(remainingMs) || remainingMs < 0) return normalized;

      var expiresAt = new Date(Date.now() + remainingMs).toISOString();
      normalized.status_effect_expires_at = expiresAt;
      normalized.statusEffectExpiresAt = expiresAt;
    }
  }

  return normalized;
}




function clampNumber(value, minValue, maxValue) {
  value = Number(value || 0);
  if (!isFinite(value)) value = 0;
  if (value < minValue) return minValue;
  if (value > maxValue) return maxValue;
  return value;
}

function getActorPayload(actor) {
  if (!actor) return {};
  var payload = actor.payload_json || actor.payloadJson || actor.item_payload_json || actor.effect_json || {};
  if (typeof payload === 'string') {
    try { return JSON.parse(payload); } catch (e) { return {}; }
  }
  return payload || {};
}

function getNestedNumber(obj, paths, fallback) {
  for (var i = 0; i < paths.length; i++) {
    var path = paths[i].split('.');
    var cur = obj;
    var ok = true;
    for (var p = 0; p < path.length; p++) {
      if (!cur || cur[path[p]] == null) { ok = false; break; }
      cur = cur[path[p]];
    }
    if (ok) {
      var n = Number(cur);
      if (isFinite(n)) return n;
    }
  }
  return fallback;
}

function getActorStat(actor, stat, fallback) {
  if (!actor) return Number(fallback || 0);
  var stats = actor.stats || actor.total_stats || {};
  var payload = getActorPayload(actor);

  var aliases = [stat];
  if (stat === 'attack_power') aliases.push('attackPower');
  if (stat === 'magic_power') aliases.push('magicPower');
  if (stat === 'defense') aliases.push('armor', 'baseDefense');
  if (stat === 'resistance') aliases.push('resist', 'baseResistance');
  if (stat === 'crit_chance') aliases.push('critChance');
  if (stat === 'dodge_chance') aliases.push('dodgeChance');
  if (stat === 'block_chance') aliases.push('blockChance');
  if (stat === 'block_power') aliases.push('blockPower', 'block_value', 'blockValue');
  if (stat === 'block_percent') aliases.push('blockPercent');
  if (stat === 'max_hp') aliases.push('maxHp');
  if (stat === 'max_mana') aliases.push('maxMana');
  if (stat === 'max_stamina') aliases.push('maxStamina');

  var value = null;

  for (var i = 0; i < aliases.length; i++) {
    var key = aliases[i];
    if (actor[key] != null && isFinite(Number(actor[key]))) { value = Number(actor[key]); break; }
    if (stats[key] != null && isFinite(Number(stats[key]))) { value = Number(stats[key]); break; }
    if (payload[key] != null && isFinite(Number(payload[key]))) { value = Number(payload[key]); break; }
  }

  if (value == null) value = Number(fallback || 0);

  // Buff/debuff flat and percent modifiers.
  // effect.stats: {attack_power: 10}; effect.percent_stats: {speed: -30}
  var flat = getEffectsFlatStat(actor, stat);
  var pct = getEffectsPercentStat(actor, stat);

  value = (value + flat) * (1 + pct / 100);

  return Number(value || 0);
}

function getDefaultScalingStatForDamage(damageType) {
  if (damageType === 'physical') return 'attack_power';
  if (damageType === 'healing') return 'magic_power';
  return 'magic_power';
}

function getSkillScaleValue(actor, skill, damageType) {
  var scaling = getSkillScalingStat(skill, 'none');

  if (scaling && scaling !== 'none') {
    return getActorStat(actor, scaling, 0);
  }

  var fallback = getDefaultScalingStatForDamage(damageType);
  var value = getActorStat(actor, fallback, 0);

  if (!value && damageType !== 'physical') {
    value = getActorStat(actor, 'intelligence', 0) * 2 + getActorStat(actor, 'wisdom', 0);
  }

  if (!value && damageType === 'physical') {
    value = getActorStat(actor, 'strength', 0) * 2 + getActorStat(actor, 'agility', 0);
  }

  return value;
}

function getDamageDefenseStat(defender, damageType) {
  if (damageType === 'physical') return getActorStat(defender, 'defense', 0);
  return getActorStat(defender, 'resistance', 0);
}

function getDamageTypeResistancePercent(defender, damageType) {
  if (!damageType || damageType === 'physical' || damageType === 'healing') return 0;

  var stats = (defender && (defender.stats || defender.total_stats)) || {};
  var payload = getActorPayload(defender);

  var aliases = [
    damageType + '_resistance',
    damageType + '_resist',
    'resistance_' + damageType,
    'resist_' + damageType,
    'damage_resistance_' + damageType,
    'damageResistances.' + damageType,
    'resistances.' + damageType,
    'element_resistances.' + damageType,
    'elementResistances.' + damageType
  ];

  var fromStats = getNestedNumber(stats, aliases, null);
  if (fromStats != null) return clampNumber(fromStats, -100, 95);

  var fromPayload = getNestedNumber(payload, aliases, null);
  if (fromPayload != null) return clampNumber(fromPayload, -100, 95);

  // Generic magical resistance percent affects all non-physical elemental damage.
  var genericAliases = ['magic_resistance_percent', 'magicResistancePercent', 'elemental_resistance_percent', 'elementalResistancePercent'];
  var genericStats = getNestedNumber(stats, genericAliases, null);
  if (genericStats != null) return clampNumber(genericStats, -100, 95);
  var genericPayload = getNestedNumber(payload, genericAliases, null);
  if (genericPayload != null) return clampNumber(genericPayload, -100, 95);

  return 0;
}

function getSkillNumberFromEffect(skill, keys, fallback) {
  var effect = getSkillEffectJson(skill);
  for (var i = 0; i < keys.length; i++) {
    var key = keys[i];
    if (skill && skill[key] != null && isFinite(Number(skill[key]))) return Number(skill[key]);
    if (effect && effect[key] != null && isFinite(Number(effect[key]))) return Number(effect[key]);
  }
  return Number(fallback || 0);
}

function rollPercent(chancePercent) {
  chancePercent = clampNumber(chancePercent, 0, 100);
  if (chancePercent <= 0) return false;
  return Math.random() * 100 < chancePercent;
}

function calculateCombatDamage(attacker, defender, skill, options) {
  options = options || {};

  var damageType = String(options.damageType || getSkillDamageType(skill) || 'physical');
  if (damageType === 'healing') {
    return {
      damage: 0,
      rawDamage: 0,
      damageType: damageType,
      defenseUsed: 0,
      resistancePercent: 0,
      isCrit: false,
      isDodged: false,
      isBlocked: false,
      blockAmount: 0,
      absorbed: 0
    };
  }

  var power = getSkillPower(skill, options.defaultPower || 1);
  var scaleValue = getSkillScaleValue(attacker, skill, damageType);
  var scalingMultiplier = getSkillNumberFromEffect(skill, ['scaling_multiplier', 'scalingMultiplier'], 0.7);
  var flatBonus = getSkillNumberFromEffect(skill, ['flat_bonus', 'flatBonus', 'bonus_damage', 'bonusDamage'], 0);
  var raw = power + Math.floor(scaleValue * scalingMultiplier) + flatBonus;

  var damageMultiplier = getSkillNumberFromEffect(skill, ['damage_multiplier', 'damageMultiplier'], 1);
  raw = Math.max(0, Math.floor(raw * Math.max(0, damageMultiplier)));

  // Dodge: full avoid before mitigation.
  var dodgeChance = getActorStat(defender, 'dodge_chance', 0) + getSkillNumberFromEffect(skill, ['target_dodge_bonus', 'targetDodgeBonus'], 0);
  var ignoreDodge = getSkillNumberFromEffect(skill, ['ignore_dodge', 'ignoreDodge'], 0);
  if (!ignoreDodge && rollPercent(dodgeChance)) {
    return {
      damage: 0,
      rawDamage: raw,
      damageType: damageType,
      defenseUsed: 0,
      resistancePercent: 0,
      isCrit: false,
      isDodged: true,
      isBlocked: false,
      blockAmount: 0,
      absorbed: 0
    };
  }

  // Crit: attacker crit chance + skill bonus.
  var critChance = getActorStat(attacker, 'crit_chance', 0) + getSkillNumberFromEffect(skill, ['crit_chance_bonus', 'critChanceBonus'], 0);
  var isCrit = rollPercent(critChance);
  var critMultiplier = getSkillNumberFromEffect(skill, ['crit_multiplier', 'critMultiplier'], 1.5);
  if (isCrit) raw = Math.floor(raw * Math.max(1, critMultiplier));

  // Physical uses defense. Elements/magic use resistance as magical armor.
  var defenseStat = getDamageDefenseStat(defender, damageType);
  var ignoreDefensePercent = clampNumber(getSkillNumberFromEffect(skill, ['ignore_defense_percent', 'ignoreDefensePercent', 'ignore_resistance_percent', 'ignoreResistancePercent'], 0), 0, 100);
  var effectiveDefense = Math.max(0, defenseStat * (1 - ignoreDefensePercent / 100));
  var flatMitigationMultiplier = getSkillNumberFromEffect(skill, ['defense_mitigation_multiplier', 'defenseMitigationMultiplier'], 0.5);
  var flatMitigation = Math.floor(effectiveDefense * flatMitigationMultiplier);

  var afterFlat = Math.max(1, raw - flatMitigation);

  // Magic resistance percent + elemental resistance percent.
  var resistancePercent = getDamageTypeResistancePercent(defender, damageType);
  var afterResist = Math.floor(afterFlat * (1 - resistancePercent / 100));

  // Block: chance to reduce incoming damage after defense/resists but before shields.
  var blockResult = applyBlockMitigation(defender, skill, afterResist, damageType);
  var afterBlock = blockResult.damage;

  var minDamage = Number(options.minDamage != null ? options.minDamage : 1);
  var damage = Math.max(minDamage, afterBlock);

  return {
    damage: damage,
    rawDamage: raw,
    damageType: damageType,
    defenseUsed: Math.floor(effectiveDefense),
    resistancePercent: resistancePercent,
    isCrit: isCrit,
    isDodged: false,
    isBlocked: blockResult.isBlocked,
    blockAmount: blockResult.blockAmount,
    absorbed: 0
  };
}

function calculateSkillDamage(player, mob, skill) {
  return calculateCombatDamage(player, mob, skill, { defaultPower: 1 }).damage;
}

function calculatePlayerSkillDamageResult(player, mob, skill) {
  return calculateCombatDamage(player, mob, skill, { defaultPower: 1 });
}

function calculateMobSkillDamage(mob, player, skill) {
  return calculateCombatDamage(mob, player, skill, { defaultPower: mob.attackPower || 1 }).damage;
}

function calculateMobSkillDamageResult(mob, player, skill) {
  return calculateCombatDamage(mob, player, skill, { defaultPower: mob.attackPower || 1 });
}

function calculateMobBasicDamageResult(mob, player) {
  var skill = {
    skill_code: 'mob_basic_attack',
    damage_type: mob.damageType || 'physical',
    target_type: 'enemy_single',
    scaling_stat: 'attack_power',
    power: Math.max(1, Math.floor(Number(mob.attackPower || 1) * 0.45)),
    effect_json: {}
  };
  return calculateCombatDamage(mob, player, skill, { defaultPower: mob.attackPower || 1 });
}

function calculateHealingAmount(actor, skill) {
  var power = getSkillPower(skill, 1);
  var damageType = getSkillDamageType(skill);
  var scaleValue = getSkillScaleValue(actor, skill, damageType === 'healing' ? 'healing' : damageType);
  var scalingMultiplier = getSkillNumberFromEffect(skill, ['healing_scaling_multiplier', 'healingScalingMultiplier', 'scaling_multiplier', 'scalingMultiplier'], 0.6);
  var flatBonus = getSkillNumberFromEffect(skill, ['flat_heal_bonus', 'flatHealBonus', 'flat_bonus', 'flatBonus'], 0);
  var amount = Math.max(1, power + Math.floor(scaleValue * scalingMultiplier) + flatBonus);

  var critChance = getActorStat(actor, 'crit_chance', 0) + getSkillNumberFromEffect(skill, ['crit_chance_bonus', 'critChanceBonus'], 0);
  if (rollPercent(critChance)) {
    amount = Math.floor(amount * getSkillNumberFromEffect(skill, ['crit_multiplier', 'critMultiplier'], 1.5));
  }

  return amount;
}

function isDirectHealingSkill(skill) {
  var effect = getSkillEffectJson(skill);
  return getSkillDamageType(skill) === 'healing' ||
    effect.heal != null ||
    effect.healing != null ||
    effect.instant_heal != null ||
    effect.instantHeal != null;
}

function applyPlayerHealing(ctx, nk, logger, dispatcher, state, caster, skill, skillCode, centerX, centerY) {
  var targetType = getSkillTargetType(skill);
  var amount = isDirectHealingSkill(skill) ? calculateHealingAmount(caster, skill) : 0;
  var radius = getSkillAreaRadius(skill, 120);
  var targets = [];

  // Новая логика: ally heal лечит не одного выбранного союзника,
  // а всех живых игроков рядом с кастером/точкой. Self лечит только себя.
  if (targetType === 'ally_area' || targetType === 'ally_single') {
    targets = findPlayersAroundPoint(state, centerX, centerY, radius, true);

    // Если в радиусе почему-то никого нет, хотя кастер жив — лечим кастера.
    if (!targets.length && caster && !caster.isDead && caster.hp > 0) {
      targets = [caster];
    }
  } else {
    targets = [caster];
    radius = 0;
    centerX = caster.x;
    centerY = caster.y;
  }

  var results = [];

  for (var i = 0; i < targets.length; i++) {
    var target = targets[i];
    if (!target || target.isDead || target.hp <= 0) continue;

    var before = Number(target.hp || 0);
    var healed = 0;
    var response = null;

    if (Number(target.hp || 0) < Number(target.maxHp || 1)) {
      response = applyCharacterResourceDelta(ctx, nk, logger, target, {
        hpDelta: amount
      }, 'skill_heal', {
        skillCode: skillCode,
        heal: amount,
        casterUserId: caster.userId,
        targetUserId: target.userId,
        targetType: targetType,
        centerX: centerX,
        centerY: centerY,
        radius: radius
      });

      if (!response) continue;
      healed = Math.max(0, Number(target.hp || 0) - before);
    }

    var applied = applySkillEffectsToTarget(target, caster, skill, { heal: healed, targetType: targetType });
    var selectedStatusEffects = getPlayerStatusEffectsOnHit(caster, skill, skillCode);
    var appliedSelectedStatusEffects = applySelectedStatusEffectsToTarget(target, caster, selectedStatusEffects, skillCode);
    var persistedStatusEffects = buildAppliedStatusEffectPersistSpecs(selectedStatusEffects, appliedSelectedStatusEffects);

    if (persistedStatusEffects.length) {
      var statusResponse = applyCharacterResourceDelta(ctx, nk, logger, target, {
        hpDelta: 0
      }, 'skill_status_effect', {
        skillCode: skillCode,
        casterUserId: caster.userId,
        targetUserId: target.userId,
        targetType: targetType,
        status_effects_on_hit: persistedStatusEffects,
        statusEffectsOnHit: persistedStatusEffects,
        applied_status_effects: appliedSelectedStatusEffects,
        appliedStatusEffects: appliedSelectedStatusEffects
      });

      if (!statusResponse) continue;
    }

    for (var a = 0; a < appliedSelectedStatusEffects.length; a++) {
      applied.push(appliedSelectedStatusEffects[a]);
    }

    if (healed <= 0 && !applied.length) continue;

    results.push({
      type: 'player',
      userId: target.userId,
      characterId: target.characterId,
      amount: healed,
      hp: target.hp,
      maxHp: target.maxHp,
      effects: applied
    });
  }

  if (!results.length) return false;

  broadcastJson(dispatcher, logger, OpCode.SkillResult, {
    casterUserId: caster.userId,
    characterId: caster.characterId,
    skillCode: skillCode,
    skillTitle: getSkillTitle(skill),
    resultType: 'heal',
    targetType: targetType,
    targets: results,
    centerX: centerX,
    centerY: centerY,
    radius: (targetType === 'ally_area' || targetType === 'ally_single') ? radius : 0
  }, null, null, true, 'SkillResult:heal');

  return true;
}


function getSkillCode(skill) {
  return String((skill && (
    skill.skill_code ||
    skill.skillCode ||
    skill.code ||
    skill.weapon_skill_code ||
    skill.weaponSkillCode ||
    skill.active_skill_code ||
    skill.activeSkillCode ||
    skill.slug
  )) || '');
}

function getSkillTitle(skill) {
  return String((skill && (skill.skill_title || skill.skillTitle || skill.title)) || getSkillCode(skill));
}

function getSkillDamageType(skill) {
  return String((skill && (skill.damage_type || skill.damageType)) || 'physical');
}

function getSkillTargetType(skill) {
  return String((skill && (skill.target_type || skill.targetType)) || 'enemy_single');
}

function getSkillScalingStat(skill, fallback) {
  return String((skill && (skill.scaling_stat || skill.scalingStat)) || fallback || 'none');
}

function getSkillPower(skill, fallback) {
  return Number((skill && skill.power != null ? skill.power : fallback) || 0);
}

function getSkillResourceType(skill) {
  return String((skill && (skill.resource_type || skill.resourceType)) || 'none');
}

function getSkillResourceCost(skill) {
  return Number((skill && (skill.resource_cost != null ? skill.resource_cost : skill.resourceCost)) || 0);
}

function getSkillCooldownMs(skill, fallbackSeconds) {
  return Number((skill && (skill.cooldown_seconds != null ? skill.cooldown_seconds : skill.cooldownSeconds)) || fallbackSeconds || 1) * 1000;
}

function getSkillRange(skill, fallback) {
  return Number((skill && (skill.range_pixels != null ? skill.range_pixels : skill.rangePixels)) || fallback || 64);
}

function getSkillEffectJson(skill) {
  var effect = skill && (skill.effect_json || skill.effectJson);
  if (!effect) return {};
  if (typeof effect === 'string') {
    try { return JSON.parse(effect); } catch (e) { return {}; }
  }
  return effect;
}

function getSkillAreaRadius(skill, fallback) {
  var effect = getSkillEffectJson(skill);
  return Number(
    effect.area_radius_pixels ||
    effect.radius_pixels ||
    effect.aoe_radius ||
    effect.radius ||
    (skill && (skill.area_radius_pixels || skill.areaRadiusPixels)) ||
    fallback ||
    96
  );
}

function isHealingSkill(skill) {
  var damageType = getSkillDamageType(skill);
  var targetType = getSkillTargetType(skill);

  return (
    damageType === 'healing' ||
    targetType === 'self' ||
    targetType === 'ally_single' ||
    targetType === 'ally_area'
  );
}

function normalizeMobSkills(slots) {
  var result = [];

  for (var i = 0; i < (slots || []).length; i++) {
    var slot = slots[i] || {};
    var skill = slot.skill || slot;

    if (!skill) continue;

    var normalized = {};

    for (var key in skill) normalized[key] = skill[key];

    normalized.skill_code = normalized.skill_code || normalized.skillCode || normalized.code || '';
    normalized.skill_title = normalized.skill_title || normalized.skillTitle || normalized.title || normalized.skill_code;

    normalized.slot_number = slot.slot_number || slot.slotNumber || normalized.slot_number || i + 1;
    normalized.weight = Number(slot.weight || normalized.weight || 100);
    normalized.min_hp_percent = Number(slot.min_hp_percent != null ? slot.min_hp_percent : (slot.minHpPercent != null ? slot.minHpPercent : 0));
    normalized.max_hp_percent = Number(slot.max_hp_percent != null ? slot.max_hp_percent : (slot.maxHpPercent != null ? slot.maxHpPercent : 100));

    if (slot.cooldown_override_seconds != null) normalized.cooldown_seconds = slot.cooldown_override_seconds;
    if (slot.cooldownOverrideSeconds != null) normalized.cooldown_seconds = slot.cooldownOverrideSeconds;
    if (slot.resource_cost_override != null) normalized.resource_cost = slot.resource_cost_override;
    if (slot.resourceCostOverride != null) normalized.resource_cost = slot.resourceCostOverride;

    result.push(normalized);
  }

  return result;
}

function findMobsAroundPoint(state, x, y, radius, aliveOnly) {
  var result = [];

  for (var id in state.mobs) {
    var mob = state.mobs[id];
    if (aliveOnly && (mob.state === 'dead' || mob.hp <= 0)) continue;

    if (distance(x, y, mob.x, mob.y) <= radius) {
      result.push(mob);
    }
  }

  return result;
}

function findPlayersAroundPoint(state, x, y, radius, aliveOnly) {
  var result = [];

  for (var userId in state.players) {
    var player = state.players[userId];
    if (aliveOnly && (player.isDead || player.hp <= 0)) continue;

    if (distance(x, y, player.x, player.y) <= radius) {
      result.push(player);
    }
  }

  return result;
}

function canMobPaySkillCost(mob, skill) {
  var resourceType = getSkillResourceType(skill);
  var cost = getSkillResourceCost(skill);

  if (cost <= 0 || resourceType === 'none') return true;
  if (resourceType === 'mana') return Number(mob.mana || 0) >= cost;
  if (resourceType === 'stamina') return Number(mob.stamina || 0) >= cost;
  if (resourceType === 'health') return Number(mob.hp || 0) > cost;

  return true;
}

function payMobSkillCost(mob, skill) {
  var resourceType = getSkillResourceType(skill);
  var cost = getSkillResourceCost(skill);

  if (cost <= 0 || resourceType === 'none') return;
  if (resourceType === 'mana') mob.mana = Math.max(0, Number(mob.mana || 0) - cost);
  if (resourceType === 'stamina') mob.stamina = Math.max(0, Number(mob.stamina || 0) - cost);
  if (resourceType === 'health') mob.hp = Math.max(1, Number(mob.hp || 1) - cost);
}

function getMobHpPercent(mob) {
  return Math.floor((Number(mob.hp || 0) / Math.max(1, Number(mob.maxHp || 1))) * 100);
}

function isMobSkillOnCooldown(mob, skill, now) {
  if (!mob || !skill) return false;
  var code = getSkillCode(skill);
  if (!code) return false;
  return Boolean(mob.cooldowns && mob.cooldowns['skill:' + code] && mob.cooldowns['skill:' + code] > now);
}

function chooseMobSkill(state, mob, target, dist, now) {
  var candidates = [];
  var hpPercent = getMobHpPercent(mob);

  for (var i = 0; i < (mob.skills || []).length; i++) {
    var skill = mob.skills[i];
    var code = getSkillCode(skill);
    if (!code) continue;

    if (mob.cooldowns && mob.cooldowns['skill:' + code] && mob.cooldowns['skill:' + code] > now) continue;

    var minHp = Number(skill.min_hp_percent != null ? skill.min_hp_percent : 0);
    var maxHp = Number(skill.max_hp_percent != null ? skill.max_hp_percent : 100);
    if (hpPercent < minHp || hpPercent > maxHp) continue;

    if (!canMobPaySkillCost(mob, skill)) continue;

    var targetType = getSkillTargetType(skill);
    var range = getSkillRange(skill, mob.attackRange);

    if (isHealingSkill(skill)) {
      if (targetType === 'self' && mob.hp >= mob.maxHp) continue;
      if (targetType === 'ally_single' || targetType === 'ally_area') {
        var ally = findLowestHpMobAlly(state, mob, getSkillAreaRadius(skill, 120));
        if (!ally) continue;
      }
      candidates.push(skill);
      continue;
    }

    if (!target || target.isDead || target.hp <= 0) continue;

    if (targetType === 'enemy_area' || targetType === 'point') {
      if (dist <= range + getSkillAreaRadius(skill, 96)) candidates.push(skill);
    } else if (dist <= range + 12) {
      candidates.push(skill);
    }
  }

  if (!candidates.length) return null;

  var totalWeight = 0;
  for (var c = 0; c < candidates.length; c++) totalWeight += Math.max(1, Number(candidates[c].weight || 100));

  var roll = Math.random() * totalWeight;
  var acc = 0;

  for (var j = 0; j < candidates.length; j++) {
    acc += Math.max(1, Number(candidates[j].weight || 100));
    if (roll <= acc) return candidates[j];
  }

  return candidates[0];
}

function findLowestHpMobAlly(state, mob, radius) {
  var best = null;
  var bestPercent = 101;

  for (var id in state.mobs) {
    var ally = state.mobs[id];

    if (ally.state === 'dead' || ally.hp <= 0) continue;
    if (distance(mob.x, mob.y, ally.x, ally.y) > radius) continue;

    var hpPercent = getMobHpPercent(ally);
    if (hpPercent < bestPercent && hpPercent < 100) {
      best = ally;
      bestPercent = hpPercent;
    }
  }

  return best;
}

function applyMobHealing(dispatcher, state, mob, skill) {
  var targetType = getSkillTargetType(skill);
  var radius = getSkillAreaRadius(skill, 120);
  var amount = calculateHealingAmount(mob, skill);
  var targets = [];

  if (targetType === 'ally_area' || targetType === 'ally_single') {
    // Новая логика: лечим всех союзных мобов рядом, а не одного выбранного союзника.
    targets = findMobsAroundPoint(state, mob.x, mob.y, radius, true);
  } else {
    targets = [mob];
  }

  var results = [];

  for (var i = 0; i < targets.length; i++) {
    var target = targets[i];
    if (!target || target.state === 'dead' || target.hp <= 0) continue;

    var before = target.hp;
    target.hp = Math.min(target.maxHp, target.hp + amount);
    var healed = target.hp - before;
    var applied = applySkillEffectsToTarget(target, mob, skill, { heal: healed, targetType: targetType });

    if (healed <= 0 && !applied.length) continue;

    results.push({
      type: 'mob',
      mobId: target.id,
      amount: healed,
      hp: target.hp,
      maxHp: target.maxHp,
      effects: applied
    });
  }

  if (results.length) {
    broadcastJson(dispatcher, null, OpCode.SkillResult, {
      casterMobId: mob.id,
      skillCode: getSkillCode(skill),
      skillTitle: getSkillTitle(skill),
      resultType: 'heal',
      targets: results,
      centerX: mob.x,
      centerY: mob.y,
      radius: targetType === 'ally_area' ? radius : 0
    }, null, null, true, 'SkillResult:mob-heal');
  }

  return results.length > 0;
}



function getEffects(actor) {
  if (!actor.effects) actor.effects = [];
  return actor.effects;
}

function getShields(actor) {
  if (!actor.shields) actor.shields = [];
  return actor.shields;
}

function normalizeEffectDuration(effect, fallbackSeconds) {
  var payload = effect && (effect.payload || effect.effect_payload_json || effect.effectPayloadJson || {});
  var fromPayload = getStatusDurationMs(effect || {}, payload, Number(fallbackSeconds || 3));
  if (fromPayload > 0) return fromPayload;

  return Math.max(100, Number(
    effect.duration_ms || effect.durationMs ||
    (effect.duration_seconds != null ? effect.duration_seconds * 1000 : 0) ||
    (effect.durationSeconds != null ? effect.durationSeconds * 1000 : 0) ||
    fallbackSeconds * 1000 || 3000
  ));
}

function addStatusEffect(target, effect) {
  if (!target || !effect) return null;

  effect = ensurePeriodicEffectShape(applyStatusEffectRuntimeShape(enrichStatusEffectSpec(effect)));

  var entityKind = getTargetEntityKind(target);
  var effectIsPeriodic = isPeriodicStatusEffect(effect);
  if (entityKind === 'mob') {
    effect.persistent = false;
  } else if (entityKind === 'player') {
    // Periodic effects (DoT/HoT) on players are owned by Nakama runtime.
    // Stat/control buffs/debuffs remain marked persistent so Django keeps them.
    if (effectIsPeriodic) {
      effect.persistent = false;
    } else if (effect.persistent !== false) {
      effect.persistent = true;
    }
  }

  var now = Date.now();
  var code = String(effect.code || effect.type || ('effect_' + now + '_' + Math.floor(Math.random() * 99999)));
  var durationMs = normalizeEffectDuration(effect, 3);
  var maxStacks = Math.max(1, Number(effect.max_stacks || effect.maxStacks || 1));
  var stacks = Math.max(1, Number(effect.stacks || 1));

  var list = getEffects(target);

  if (maxStacks === 1) {
    for (var i = list.length - 1; i >= 0; i--) {
      if (String(list[i].code) === code) list.splice(i, 1);
    }
  } else {
    var existingStacks = 0;
    for (var j = 0; j < list.length; j++) {
      if (String(list[j].code) === code) existingStacks += Number(list[j].stacks || 1);
    }
    stacks = Math.max(1, Math.min(stacks, maxStacks - existingStacks));
    if (stacks <= 0) return null;
  }

  var tickMs = Math.max(100, Number(effect.tick_ms || effect.tickMs || (effect.tick_seconds != null ? effect.tick_seconds * 1000 : 0) || (effect.tickSeconds != null ? effect.tickSeconds * 1000 : 0) || 1000));
  var periodicKind = String(effect.kind || effect.type || 'buff').toLowerCase();
  if ((periodicKind === 'debuff' || periodicKind === 'buff') && hasPeriodicStatusPayload(effect)) {
    effect = ensurePeriodicEffectShape(effect);
    periodicKind = String(effect.kind || effect.type || 'buff').toLowerCase();
  }
  var isPeriodic = periodicKind === 'dot' || periodicKind === 'hot' || Number(effect.tickPower || effect.tick_power || 0) > 0 || hasPeriodicStatusPayload(effect);
  var firstTickAt;
  if (isPeriodic) {
    // First tick on the next match-loop frame.
    firstTickAt = now;
  } else if (Number(effect.nextTickAt || effect.next_tick_at || 0) > now) {
    firstTickAt = Number(effect.nextTickAt || effect.next_tick_at);
  } else {
    firstTickAt = now + tickMs;
  }

  var e = {
    code: code,
    title: String(effect.title || effect.name || code),
    kind: String(
      effect.kind ||
      effect.type ||
      (hasPeriodicStatusPayload(effect) ? (isStatusHotEffect(effect) ? 'hot' : 'dot') : 'buff')
    ),
    persistent: Boolean(effect.persistent),
    level: Math.max(1, Number(effect.level || 1)),
    sourceUserId: effect.sourceUserId || '',
    sourceMobId: effect.sourceMobId || '',
    skillCode: effect.skillCode || '',
    damageType: String(effect.damage_type || effect.damageType || effect.element || 'physical'),
    power: Number(effect.power || effect.amount || 0),
    tickPower: Number(effect.tick_power || effect.tickPower || effect.power || effect.amount || 0),
    tickMs: tickMs,
    nextTickAt: firstTickAt,
    expiresAt: Number(effect.expiresAt || effect.expires_at || 0) > now ? Number(effect.expiresAt || effect.expires_at) : now + durationMs,
    stats: effect.stats || effect.flat_stats || effect.flatStats || {},
    percentStats: effect.percent_stats || effect.percentStats || {},
    control: effect.control || '',
    slowPercent: Number(effect.slow_percent || effect.slowPercent || 0),
    blockBonus: Number(effect.block_bonus || effect.blockBonus || 0),
    stacks: stacks,
    maxStacks: maxStacks,
    max_stacks: maxStacks,
    payload: effect.payload || {},
    effect_payload_json: firstStatusObject(
      effect.effect_payload_json,
      effect.effectPayloadJson,
      effect.effectPayload,
      effect.payload && effect.payload.statusEffect && effect.payload.statusEffect.effect_payload_json,
      effect.payload && effect.payload.statusEffect && effect.payload.statusEffect.effectPayloadJson,
      effect.payload && effect.payload.statusEffect && effect.payload.statusEffect.effectPayload
    ) || effect.effect_payload_json || effect.effectPayloadJson || {}
  };

  list.push(e);

  if (target.baseMaxHp != null) {
    refreshMobResourceCapsFromEffects(target, false);
  }

  return e;
}

function addShield(target, shield) {
  if (!target || !shield) return null;
  var now = Date.now();
  var amount = Number(shield.amount || shield.power || shield.value || shield.shield || 0);
  if (amount <= 0) return null;

  var durationMs = normalizeEffectDuration(shield, 5);
  var s = {
    code: String(shield.code || shield.type || 'shield'),
    title: String(shield.title || 'Щит'),
    amount: amount,
    remaining: amount,
    expiresAt: now + durationMs,
    sourceUserId: shield.sourceUserId || '',
    sourceMobId: shield.sourceMobId || '',
    skillCode: shield.skillCode || ''
  };

  getShields(target).push(s);
  return s;
}

function cleanupEffects(actor, now) {
  if (!actor) return;
  now = now || Date.now();

  if (actor.effects) {
    var beforeEffects = actor.effects.length;
    actor.effects = actor.effects.filter(function (e) { return !e.expiresAt || e.expiresAt > now; });
    if (beforeEffects !== actor.effects.length && actor.baseMaxHp != null) {
      refreshMobResourceCapsFromEffects(actor, false);
    }
  }

  if (actor.shields) {
    actor.shields = actor.shields.filter(function (s) { return Number(s.remaining || 0) > 0 && (!s.expiresAt || s.expiresAt > now); });
  }
}

function getEffectsFlatStat(actor, stat) {
  cleanupEffects(actor, Date.now());
  var sum = 0;
  var list = actor && actor.effects ? actor.effects : [];
  for (var i = 0; i < list.length; i++) {
    var e = list[i];
    var stats = e.stats || {};
    var value = stats[stat];
    if (value == null && stat === 'attack_power') value = stats.attackPower;
    if (value == null && stat === 'magic_power') value = stats.magicPower;
    if (value == null && stat === 'crit_chance') value = stats.critChance;
    if (value == null && stat === 'dodge_chance') value = stats.dodgeChance;
    if (value == null && stat === 'block_chance') value = stats.blockChance;
    if (value == null && stat === 'block_power') value = stats.blockPower;
    if (value != null && isFinite(Number(value))) sum += Number(value) * Number(e.stacks || 1);
  }
  return sum;
}

function getEffectsPercentStat(actor, stat) {
  cleanupEffects(actor, Date.now());
  var sum = 0;
  var list = actor && actor.effects ? actor.effects : [];
  for (var i = 0; i < list.length; i++) {
    var e = list[i];
    var stats = e.percentStats || e.percent_stats || {};
    var value = stats[stat];
    if (value == null && stat === 'attack_power') value = stats.attackPower;
    if (value == null && stat === 'magic_power') value = stats.magicPower;
    if (value == null && stat === 'crit_chance') value = stats.critChance;
    if (value == null && stat === 'dodge_chance') value = stats.dodgeChance;
    if (value == null && stat === 'speed') value = stats.move_speed || stats.moveSpeed;
    if (value != null && isFinite(Number(value))) sum += Number(value) * Number(e.stacks || 1);
  }
  return sum;
}

function hasControlEffect(actor, control) {
  cleanupEffects(actor, Date.now());
  var list = actor && actor.effects ? actor.effects : [];
  for (var i = 0; i < list.length; i++) {
    if (String(list[i].control || list[i].kind) === control) return true;
    if (control === 'stun' && String(list[i].kind) === 'stun') return true;
    if (control === 'root' && String(list[i].kind) === 'root') return true;
    if (control === 'silence' && String(list[i].kind) === 'silence') return true;
  }
  return false;
}

function getEffectiveMoveSpeed(actor, fallback) {
  var speed = getActorStat(actor, 'speed', fallback || 80);
  var slow = 0;
  var list = actor && actor.effects ? actor.effects : [];
  for (var i = 0; i < list.length; i++) {
    slow += Number(list[i].slowPercent || 0) * Number(list[i].stacks || 1);
  }
  slow = clampNumber(slow, 0, 95);
  return Math.max(0, speed * (1 - slow / 100));
}

function applyBlockMitigation(defender, skill, incomingDamage, damageType) {
  incomingDamage = Math.max(0, Math.floor(Number(incomingDamage || 0)));

  var ignoreBlock = getSkillNumberFromEffect(skill, ['ignore_block', 'ignoreBlock'], 0);
  if (ignoreBlock || incomingDamage <= 0) {
    return { damage: incomingDamage, isBlocked: false, blockAmount: 0 };
  }

  var blockChance = getActorStat(defender, 'block_chance', 0) + getEffectsFlatStat(defender, 'block_chance');
  var canBlockMagic = Boolean(getSkillNumberFromEffect(skill, ['can_block_magic', 'canBlockMagic'], 0));

  if (damageType !== 'physical' && !canBlockMagic) {
    blockChance = Math.floor(blockChance * 0.35);
  }

  if (!rollPercent(blockChance)) {
    return { damage: incomingDamage, isBlocked: false, blockAmount: 0 };
  }

  var blockPower = getActorStat(defender, 'block_power', 0) || getActorStat(defender, 'block_value', 0) || getActorStat(defender, 'defense', 0) * 0.5;
  var blockPercent = getActorStat(defender, 'block_percent', 0);
  var effectBlockPercent = getSkillNumberFromEffect(skill, ['target_block_percent_bonus', 'targetBlockPercentBonus'], 0);
  blockPercent += effectBlockPercent;

  var amount = Math.floor(Number(blockPower || 0) + incomingDamage * clampNumber(blockPercent, 0, 95) / 100);
  amount = Math.max(1, Math.min(incomingDamage - 1, amount));

  return { damage: Math.max(1, incomingDamage - amount), isBlocked: true, blockAmount: amount };
}

function absorbDamageWithShields(target, incomingDamage) {
  cleanupEffects(target, Date.now());
  var damage = Math.max(0, Math.floor(Number(incomingDamage || 0)));
  var absorbed = 0;
  var shields = getShields(target);

  for (var i = 0; i < shields.length && damage > 0; i++) {
    var shield = shields[i];
    var take = Math.min(damage, Number(shield.remaining || 0));
    shield.remaining = Number(shield.remaining || 0) - take;
    damage -= take;
    absorbed += take;
  }

  cleanupEffects(target, Date.now());
  return { damage: damage, absorbed: absorbed };
}

function makeEffectFromSpec(spec, source, skill, kindFallback) {
  spec = spec || {};
  var code = String(spec.code || spec.type || kindFallback || 'effect');
  var skillCode = getSkillCode(skill);
  var e = {};
  for (var key in spec) e[key] = spec[key];
  e.code = code;
  e.kind = String(spec.kind || spec.type || kindFallback || code);
  e.skillCode = skillCode;
  if (source && source.userId) e.sourceUserId = source.userId;
  if (source && source.id) e.sourceMobId = source.id;
  return e;
}

function applySkillEffectsToTarget(target, source, skill, context) {
  context = context || {};
  var effect = getSkillEffectJson(skill);
  var applied = [];

  function applyOne(spec, fallbackKind) {
    var e = applyStatusEffectRuntimeShape(enrichStatusEffectSpec(makeEffectFromSpec(spec, source, skill, fallbackKind)));
    var entityKind = getTargetEntityKind(target);

    if (isNakamaMatchPeriodicEffect(e) && !isNakamaRuntimeControlEffect(e)) {
      e.persistent = false;
      var periodicEffect = addStatusEffect(target, e);
      if (periodicEffect) applied.push(periodicEffect);
      return;
    }

    if (entityKind === 'player' && isDjangoBackedPlayerStatusEffect(e) && !isNakamaRuntimeControlEffect(e)) {
      applied.push({
        code: e.code,
        title: e.title,
        kind: e.kind,
        stacks: e.stacks || 1,
        level: e.level || 1
      });
      return;
    }

    e.persistent = entityKind === 'player';
    var added = addStatusEffect(target, e);
    if (added) applied.push(added);
  }

  if (effect.shield) {
    var shieldSpec = typeof effect.shield === 'object' ? effect.shield : { amount: Number(effect.shield) };
    shieldSpec.skillCode = getSkillCode(skill);
    if (source && source.userId) shieldSpec.sourceUserId = source.userId;
    if (source && source.id) shieldSpec.sourceMobId = source.id;
    var sh = addShield(target, shieldSpec);
    if (sh) applied.push({ kind: 'shield', amount: sh.amount, remaining: sh.remaining });
  }

  var buffs = effect.buffs || effect.buff || [];
  if (!Array.isArray(buffs)) buffs = [buffs];
  for (var i = 0; i < buffs.length; i++) applyOne(buffs[i], 'buff');

  var debuffs = effect.debuffs || effect.debuff || [];
  if (!Array.isArray(debuffs)) debuffs = [debuffs];
  for (var d = 0; d < debuffs.length; d++) applyOne(debuffs[d], 'debuff');

  if (effect.dot) {
    var dotSpec = typeof effect.dot === 'object' ? effect.dot : { power: Number(effect.dot) };
    dotSpec.kind = 'dot';
    dotSpec.damage_type = dotSpec.damage_type || dotSpec.damageType || getSkillDamageType(skill);
    applyOne(dotSpec, 'dot');
  }

  if (effect.hot) {
    var hotSpec = typeof effect.hot === 'object' ? effect.hot : { power: Number(effect.hot) };
    hotSpec.kind = 'hot';
    hotSpec.damage_type = 'healing';
    applyOne(hotSpec, 'hot');
  }

  if (effect.stun_seconds || effect.stunSeconds) {
    applyOne({ code: 'stun', kind: 'stun', control: 'stun', duration_seconds: Number(effect.stun_seconds || effect.stunSeconds) }, 'stun');
  }
  if (effect.root_seconds || effect.rootSeconds) {
    applyOne({ code: 'root', kind: 'root', control: 'root', duration_seconds: Number(effect.root_seconds || effect.rootSeconds) }, 'root');
  }
  if (effect.silence_seconds || effect.silenceSeconds) {
    applyOne({ code: 'silence', kind: 'silence', control: 'silence', duration_seconds: Number(effect.silence_seconds || effect.silenceSeconds) }, 'silence');
  }
  if (effect.slow_percent || effect.slowPercent) {
    applyOne({ code: 'slow', kind: 'slow', slow_percent: Number(effect.slow_percent || effect.slowPercent), duration_seconds: Number(effect.slow_seconds || effect.slowSeconds || effect.duration_seconds || 3) }, 'slow');
  }

  return applied;
}

function applySelectedStatusEffectsToTarget(target, source, selectedEffects, skillCode) {
  var applied = [];
  var specs = selectedEffects || [];
  if (!Array.isArray(specs)) specs = specs ? [specs] : [];
  var entityKind = getTargetEntityKind(target);

  for (var i = 0; i < specs.length; i++) {
    var spec = enrichStatusEffectSpec(specs[i]);
    if (!spec || statusEffectSpecGrantsSkill(spec)) continue;
    if (!shouldApplyStatusEffect(spec)) continue;
    if (!isStatusEffectApplicableToTarget(spec, target)) continue;

    var periodicApplied = tryApplyPeriodicStatusEffectFromSpec(target, source, spec, skillCode);
    if (periodicApplied) {
      applied.push(periodicApplied);
      continue;
    }

    var normalized = normalizeCharacterStatusEffects([spec]);
    if (!normalized.length) continue;

    var effect = normalized[0];
    effect.skillCode = skillCode || effect.skillCode || '';
    if (source && source.userId) effect.sourceUserId = source.userId;
    if (source && source.id) effect.sourceMobId = source.id;

    var payload = effect.payload || {};
    var statusEffectPayload = payload.statusEffect && typeof payload.statusEffect === 'object'
      ? payload.statusEffect
      : spec;
    var statusEffectTemplate = statusEffectPayload.template && typeof statusEffectPayload.template === 'object'
      ? statusEffectPayload.template
      : {};
    var templatePayload = resolveStatusEffectPayload(spec);
    if (!templatePayload || !Object.keys(templatePayload).length) {
      templatePayload = resolveStatusEffectPayload(statusEffectPayload);
    }

    if (templatePayload.shield) {
      var shieldSpec = typeof templatePayload.shield === 'object' ? templatePayload.shield : { amount: Number(templatePayload.shield) };
      shieldSpec.skillCode = effect.skillCode;
      shieldSpec.sourceUserId = effect.sourceUserId;
      shieldSpec.sourceMobId = effect.sourceMobId;
      var shield = addShield(target, shieldSpec);
      if (shield) applied.push({ kind: 'shield', amount: shield.amount, remaining: shield.remaining, code: effect.code, title: effect.title });
      continue;
    }

    if (isNakamaMatchPeriodicEffect(effect) && !isNakamaRuntimeControlEffect(effect)) {
      effect.persistent = false;
      var runtimePeriodic = addStatusEffect(target, effect);
      if (runtimePeriodic) applied.push(runtimePeriodic);
      continue;
    }

    if (entityKind === 'player' && isDjangoBackedPlayerStatusEffect(effect) && !isNakamaRuntimeControlEffect(effect)) {
      applied.push({
        code: effect.code,
        title: effect.title,
        kind: effect.kind,
        stacks: effect.stacks || 1,
        level: effect.level || 1
      });
      continue;
    }

    effect.persistent = entityKind === 'player';
    var added = addStatusEffect(target, effect);
    if (added) applied.push(added);
  }

  return applied;
}

function statusEffectSpecGrantsSkill(spec) {
  if (!spec || typeof spec !== 'object') return false;

  var payload = spec.payload && typeof spec.payload === 'object' ? spec.payload : {};
  var statusEffectPayload = payload.statusEffect && typeof payload.statusEffect === 'object'
    ? payload.statusEffect
    : {};
  var template = statusEffectPayload.template && typeof statusEffectPayload.template === 'object'
    ? statusEffectPayload.template
    : (spec.template && typeof spec.template === 'object' ? spec.template : {});

  return Boolean(
    spec.granted_skill ||
    spec.grantedSkill ||
    statusEffectPayload.granted_skill ||
    statusEffectPayload.grantedSkill ||
    template.granted_skill ||
    template.grantedSkill
  );
}

function statusEffectSpecPayloadScore(spec) {
  spec = enrichStatusEffectSpec(spec || {});
  var payload = resolveStatusEffectPayload(spec);
  var score = payload ? Object.keys(payload).length : 0;
  if (hasDotPayloadInStatusPayload(payload) || hasHotPayloadInStatusPayload(payload)) score += 40;
  var tickPower = Number(spec.tickPower || spec.tick_power || spec.power || 0);
  if (tickPower > 0) score += 20 + tickPower;
  if (spec.title) score += 2;
  if (spec.effect_payload_json && typeof spec.effect_payload_json === 'object') score += 15;
  if (spec.effectPayloadJson && typeof spec.effectPayloadJson === 'object') score += 15;
  return score;
}

function mergeStatusEffectSpecLists() {
  var mergedByCode = {};
  var order = [];

  for (var a = 0; a < arguments.length; a++) {
    var list = arguments[a];
    if (!Array.isArray(list)) list = list ? [list] : [];

    for (var i = 0; i < list.length; i++) {
      var spec = enrichStatusEffectSpec(list[i]);
      if (!spec) continue;

      var code = getStatusEffectSpecCode(spec);
      var key = code || ('spec:' + a + ':' + i);
      var existing = mergedByCode[key];

      if (!existing) {
        mergedByCode[key] = spec;
        order.push(key);
        continue;
      }

      if (statusEffectSpecPayloadScore(spec) >= statusEffectSpecPayloadScore(existing)) {
        mergedByCode[key] = spec;
      }
    }
  }

  var merged = [];
  for (var j = 0; j < order.length; j++) {
    if (mergedByCode[order[j]]) merged.push(mergedByCode[order[j]]);
  }
  return merged;
}

function getPlayerStatusEffectsOnHit(player, skill, skillCode) {
  var effectJson = getSkillEffectJson(skill);
  var skillEffects = effectJson.status_effects_on_hit || effectJson.statusEffectsOnHit || skill.status_effects_on_hit || skill.statusEffectsOnHit || [];
  if (!Array.isArray(skillEffects)) skillEffects = skillEffects ? [skillEffects] : [];

  var profile = player && (player.basicAttackProfile || player.basic_attack_profile) ? (player.basicAttackProfile || player.basic_attack_profile) : {};
  var profileEffects = profile.status_effects_on_hit || profile.statusEffectsOnHit || [];
  if (!Array.isArray(profileEffects)) profileEffects = profileEffects ? [profileEffects] : [];

  var basicEffects = player.basicAttackStatusEffectsOnHit || player.basic_attack_status_effects_on_hit || [];
  if (!Array.isArray(basicEffects)) basicEffects = basicEffects ? [basicEffects] : [];

  var merged = mergeStatusEffectSpecLists(skillEffects, profileEffects, basicEffects);
  var result = [];

  for (var i = 0; i < merged.length; i++) {
    if (merged[i] && !statusEffectSpecGrantsSkill(merged[i])) result.push(merged[i]);
  }

  return result;
}

function collectStatusEffectsOnHitForAttack(player, skill, skillCode, payload) {
  var result = getPlayerStatusEffectsOnHit(player, skill, skillCode);

  if (skillCode === 'basic_attack' && payload && payload.skill) {
    var payloadSkill = normalizePlayerSkill(payload.skill, -1);
    if (getSkillCode(payloadSkill) === 'basic_attack') {
      result = mergeStatusEffectSpecLists(result, getPlayerStatusEffectsOnHit(player, payloadSkill, skillCode));
    }
  }

  return result;
}

function ensureFreshStatusEffectsOnHitForAttack(ctx, nk, logger, state, player, skill, skillCode, payload) {
  var specs = collectStatusEffectsOnHitForAttack(player, skill, skillCode, payload);
  if (specs.length || skillCode !== 'basic_attack') {
    return { specs: specs, skill: skill };
  }

  var now = Date.now();
  if (!player.nextBasicAttackStatusRefreshAt || now - player.nextBasicAttackStatusRefreshAt >= 1200) {
    player.nextBasicAttackStatusRefreshAt = now;
    refreshPlayerFromDjango(ctx, nk, logger, state, player);
    skill = getPlayerSkill(player, skillCode) || skill;
    specs = collectStatusEffectsOnHitForAttack(player, skill, skillCode, payload);
  }

  return { specs: specs, skill: skill };
}

function tryApplyPeriodicStatusEffectFromSpec(target, source, spec, skillCode) {
  spec = enrichStatusEffectSpec(spec || {});
  var code = getStatusEffectSpecCode(spec);
  if (!code) return null;

  var payload = resolveStatusEffectPayload(spec);
  var hasDot = hasDotPayloadInStatusPayload(payload);
  var hasHot = hasHotPayloadInStatusPayload(payload);

  if (!hasDot && !hasHot) {
    var builtin = getBuiltinStatusEffectSpec(code);
    if (!builtin) return null;
    spec = enrichStatusEffectSpec(Object.assign({}, builtin, spec));
    payload = resolveStatusEffectPayload(spec);
    hasDot = hasDotPayloadInStatusPayload(payload);
    hasHot = hasHotPayloadInStatusPayload(payload);
    if (!hasDot && !hasHot) return null;
  }

  var dotSection = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
  var hotSection = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);
  var isHot = hasHot && !hasDot;
  var section = isHot ? hotSection : dotSection;

  var runtimeEffect = {
    code: code,
    title: String(spec.title || spec.name || code),
    kind: isHot ? 'hot' : 'dot',
    type: isHot ? 'hot' : 'dot',
    skillCode: skillCode || spec.skillCode || '',
    sourceUserId: source && source.userId ? String(source.userId) : '',
    sourceMobId: source && source.id ? String(source.id) : '',
    damageType: String(section.damage_type || section.damageType || spec.damageType || spec.damage_type || (isHot ? 'healing' : 'physical')),
    damage_type: String(section.damage_type || section.damageType || spec.damageType || spec.damage_type || (isHot ? 'healing' : 'physical')),
    power: Number(section.power || section.amount || section.value || section.damage || 1),
    tickPower: Number(section.power || section.amount || section.value || section.damage || 1),
    tick_power: Number(section.power || section.amount || section.value || section.damage || 1),
    tickMs: getStatusTickMs(spec, payload, 1000),
    tick_ms: getStatusTickMs(spec, payload, 1000),
    maxStacks: Math.max(1, Number(section.max_stacks || section.maxStacks || spec.max_stacks || spec.maxStacks || 1)),
    max_stacks: Math.max(1, Number(section.max_stacks || section.maxStacks || spec.max_stacks || spec.maxStacks || 1)),
    stacks: Math.max(1, Number(spec.stack_count || spec.stackCount || spec.stacks || 1)),
    level: Math.max(1, Number(spec.level || 1)),
    effect_payload_json: payload,
    effectPayloadJson: payload,
    effectPayload: payload,
    durationMs: getStatusDurationMs(spec, payload, Number(section.duration_seconds || section.durationSeconds || 9))
  };

  return addStatusEffect(target, runtimeEffect);
}

function statusEffectExpiresAtMs(effect) {
  if (!effect) return 0;
  var raw = effect.expires_at || effect.expiresAt;
  if (typeof raw === 'string' && raw) {
    var parsed = Date.parse(raw);
    return isFinite(parsed) ? parsed : 0;
  }
  if (typeof raw === 'number' && isFinite(raw) && raw > 0) {
    return raw;
  }
  return 0;
}

function pruneExpiredActiveStatusEffects(player, now) {
  if (!player) return false;
  var list = player.activeStatusEffects || player.active_status_effects || [];
  if (!Array.isArray(list) || !list.length) return false;

  var changed = false;
  var fresh = [];

  for (var i = 0; i < list.length; i++) {
    var entry = list[i];
    var expiresAt = statusEffectExpiresAtMs(entry);
    if (expiresAt && expiresAt <= now) {
      changed = true;
      continue;
    }
    fresh.push(entry);
  }

  if (changed) {
    player.activeStatusEffects = fresh;
    player.active_status_effects = fresh;
  }

  return changed;
}

function ensureActorPeriodicEffectsReady(actor, actorType) {
  if (!actor) return;

  var list = getEffects(actor);
  var now = Date.now();

  for (var i = 0; i < list.length; i++) {
    var repaired = ensurePeriodicEffectShape(applyStatusEffectRuntimeShape(list[i]));
    if (!repaired) continue;
    list[i] = repaired;

    if (!isPeriodicStatusEffect(repaired)) continue;

    repaired.persistent = false;
    if (!Number(repaired.tickPower || repaired.tick_power || 0)) {
      var payload = resolveStatusEffectPayload(repaired);
      var dotSection = getStatusPayloadSection(payload, ['dot', 'damage_over_time', 'damageOverTime', 'bleed', 'burn', 'poison']);
      var hotSection = getStatusPayloadSection(payload, ['hot', 'heal_over_time', 'healOverTime', 'regen', 'regeneration', 'hp_regen', 'hpRegen']);
      var section = isStatusHotEffect(repaired) ? hotSection : dotSection;
      var power = Math.max(1, Number(section.power || section.amount || section.value || section.damage || 1));
      repaired.tickPower = power;
      repaired.tick_power = power;
      repaired.power = Math.max(Number(repaired.power || 0), power);
    }
    if (!Number(repaired.nextTickAt || 0) || Number(repaired.nextTickAt) > now + 600000) {
      repaired.nextTickAt = now;
    }
  }

  if (actorType !== 'player') return;

  var sources = [];
  if (Array.isArray(actor.activeStatusEffects)) sources = sources.concat(actor.activeStatusEffects);
  if (Array.isArray(actor.active_status_effects)) sources = sources.concat(actor.active_status_effects);
  if (!sources.length) return;

  for (var s = 0; s < sources.length; s++) {
    var spec = enrichStatusEffectSpec(sources[s]);
    var code = getStatusEffectSpecCode(spec);
    if (!code || !isNakamaMatchPeriodicEffect(spec)) continue;

    var hasTickable = false;
    for (var j = 0; j < list.length; j++) {
      if (String(list[j].code || '') !== code) continue;
      if (isPeriodicStatusEffect(list[j]) && Number(list[j].tickPower || list[j].tick_power || 0) > 0) {
        hasTickable = true;
        break;
      }
    }
    if (!hasTickable) {
      tryApplyPeriodicStatusEffectFromSpec(actor, null, spec, spec.skillCode || spec.skill_code || '');
    }
  }
}

function updateStatusEffects(ctx, logger, nk, dispatcher, state) {
  var now = Date.now();

  function tickActor(actor, actorType) {
    ensureActorPeriodicEffectsReady(actor, actorType);
    cleanupEffects(actor, now);
    if (actorType === 'player' && pruneExpiredActiveStatusEffects(actor, now)) {
      // Истёкший бафф/дебафф из Django: запрашиваем актуальные total_stats, иначе
      // в player.stats остаются устаревшие модификаторы. Дросселируем, чтобы
      // не спамить Django при пограничных таймингах.
      var minRefreshGap = 2500;
      if (!actor.nextStatusExpiryRefreshAt || actor.nextStatusExpiryRefreshAt <= now) {
        actor.nextStatusExpiryRefreshAt = now + minRefreshGap;
        try {
          refreshPlayerFromDjango(ctx, nk, logger, state, actor);
        } catch (refreshErr) {
          logger.error('refresh after expired status effects failed: %s', (refreshErr && (refreshErr.stack || refreshErr.message)) || String(refreshErr));
        }
      }
    }
    var list = actor.effects || [];

    for (var i = 0; i < list.length; i++) {
      var e = ensurePeriodicEffectShape(applyStatusEffectRuntimeShape(list[i]));
      list[i] = e;
      if (!isPeriodicStatusEffect(e)) continue;
      if (actorType === 'player' && e.persistent) continue;

      var ticksThisFrame = 0;
      while (now >= Number(e.nextTickAt || 0) && ticksThisFrame < 8) {
        ticksThisFrame++;
        e.nextTickAt = now + Math.max(100, Number(e.tickMs || 1000));
        var amount = Math.max(1, Math.floor(Number(e.tickPower || e.power || 1) * Number(e.stacks || 1) * Number(e.level || 1)));
        var dmgType = String(e.damageType || 'physical');

        if (isStatusHotEffect(e)) {
          if (actorType === 'player') {
            var beforeHp = actor.hp;
            applyCharacterResourceDelta(ctx, nk, logger, actor, { hpDelta: amount }, 'hot_tick', { effectCode: e.code, skillCode: e.skillCode });
            var healed = Math.max(0, actor.hp - beforeHp);
            if (healed > 0) {
              broadcastJson(dispatcher, logger, OpCode.SkillResult, { resultType: 'hot', targetType: 'self', targets: [{ type: 'player', userId: actor.userId, characterId: actor.characterId, amount: healed, hp: actor.hp, maxHp: actor.maxHp }], centerX: actor.x, centerY: actor.y, radius: 0, effectCode: e.code }, null, null, true, 'SkillResult:hot-player');
            }
          } else {
            var before = actor.hp;
            actor.hp = Math.min(actor.maxHp, actor.hp + amount);
            var heal = actor.hp - before;
            if (heal > 0) {
              broadcastJson(dispatcher, logger, OpCode.SkillResult, { resultType: 'hot', targets: [{ type: 'mob', mobId: actor.id, amount: heal, hp: actor.hp, maxHp: actor.maxHp }], centerX: actor.x, centerY: actor.y, radius: 0, effectCode: e.code }, null, null, true, 'SkillResult:hot-mob');
            }
          }
        } else {
          // DoT: raw damage, bypasses defense/dodge/block but respects shields.
          if (actorType === 'player') {
            var absPlayer = absorbDamageWithShields(actor, amount);
            var playerDamage = absPlayer.damage;
            var playerAbsorbed = absPlayer.absorbed;
            if (playerDamage > 0) {
              var beforeDotHp = Number(actor.hp || 0);
              var resp = applyCharacterResourceDelta(ctx, nk, logger, actor, { hpDelta: -playerDamage }, 'dot_tick', { effectCode: e.code, skillCode: e.skillCode, damageType: dmgType });
              if (!resp) {
                actor.hp = Math.max(0, beforeDotHp - playerDamage);
                logger.warn('dot_tick Django sync failed for %s, applied locally hp=%s', actor.userId, actor.hp);
              }
            }
            broadcastJson(dispatcher, logger, OpCode.PlayerHit, { targetUserId: actor.userId, characterId: actor.characterId, skillCode: e.skillCode || e.code, damage: playerDamage, hp: actor.hp, maxHp: actor.maxHp, stats: serializePlayerResources(actor), damageType: dmgType, rawDamage: amount, defenseUsed: 0, resistancePercent: 0, isCrit: false, isDodged: false, isBlocked: false, absorbed: playerAbsorbed, isDot: true }, null, null, true, 'PlayerHit:dot');
            if (actor.hp <= 0) markPlayerDead(dispatcher, state, actor, { effectCode: e.code, skillCode: e.skillCode, damageType: dmgType });
          } else {
            var absMob = absorbDamageWithShields(actor, amount);
            var mobDamage = absMob.damage;
            var mobAbsorbed = absMob.absorbed;
            actor.hp = Math.max(0, Number(actor.hp || 0) - mobDamage);
            broadcastJson(dispatcher, logger, OpCode.MobHit, { attackerUserId: e.sourceUserId || '', skillCode: e.skillCode || e.code, mobId: actor.id, damage: mobDamage, mobHp: actor.hp, mob_hp: actor.hp, mobMaxHp: actor.maxHp, mob_max_hp: actor.maxHp, damageType: dmgType, rawDamage: amount, defenseUsed: 0, resistancePercent: 0, isCrit: false, isDodged: false, isBlocked: false, absorbed: mobAbsorbed, isDot: true, is_dot: true, effectCode: e.code }, null, null, true, 'MobHit:dot');
            if (actor.hp <= 0) {
              var killer = e.sourceUserId && state.players[e.sourceUserId] ? state.players[e.sourceUserId] : null;
              if (killer) {
                killMob(ctx, logger, nk, dispatcher, state, killer, actor);
              } else {
                actor.state = 'dead';
                actor.targetUserId = null;
                actor.respawnAt = state.riftRunId ? 0 : now + 30000;
              }
            }
          }
        }
      }
    }

    cleanupEffects(actor, now);
  }

  for (var uid in state.players) {
    try {
      tickActor(state.players[uid], 'player');
    } catch (e) {
      logger.error('status effect tick failed for player %s: %s', uid, (e && (e.stack || e.message)) || String(e));
    }
  }

  for (var mid in state.mobs) {
    try {
      tickActor(state.mobs[mid], 'mob');
    } catch (e2) {
      logger.error('status effect tick failed for mob %s: %s', mid, (e2 && (e2.stack || e2.message)) || String(e2));
    }
  }
}



function summarizeRewardsForRealtime(rewards) {
  if (!rewards || typeof rewards !== 'object') return null;

  var drops = Array.isArray(rewards.drops) ? rewards.drops : [];
  var resources = Array.isArray(rewards.resources) ? rewards.resources : [];

  return {
    ok: true,
    xp: Number(rewards.xp || rewards.experience || rewards.exp || 0),
    gold: Number(rewards.gold || rewards.coins || rewards.money || 0),
    dropsCount: drops.length,
    resourcesCount: resources.length
  };
}

function killMob(ctx, logger, nk, dispatcher, state, player, mob) {
  mob.state = 'dead';
  mob.hp = 0;
  mob.targetUserId = null;
  if (state.riftRunId) {
    mob.respawnAt = 0;

    broadcastJson(dispatcher, logger, OpCode.MobDied, {
      mobId: mob.id,
      killerUserId: player.userId,
      characterId: player.characterId,
      respawnAt: 0,
      rewards: null,
      riftRunId: state.riftRunId
    }, null, null, true, 'MobDied:rift');

    return;
  }
  var spawn = findSpawn(state, mob.spawnId);
  var respawnSeconds = spawn ? Number(spawn.respawn_seconds || 30) : 30;
  mob.respawnAt = Date.now() + respawnSeconds * 1000;

  var djangoResponse = null;

  try {
    djangoResponse = httpPostJson(ctx, nk, logger, '/api/nakama/mob-killed/', {
      characterId: player.characterId,
      mobCode: mob.templateCode,
      spawnId: mob.spawnId,
      mapId: state.mapId,
      x: mob.x,
      y: mob.y,
      matchId: state.matchId || ('dynamic_world:' + state.mapId),
      partyParticipants: buildPartyRewardParticipants(state, player, mob),
      player: {
        current_hp: player.hp,
        current_mana: player.mana,
        current_stamina: player.stamina
      },
      mob: mob,
      actions: state.actions
    });
  } catch (e) {
    var errorText = e.message || String(e);

    logger.error('mob-killed Django callback failed: %s', errorText);

    sendErrorToPlayer(
      dispatcher,
      state,
      player,
      'Ошибка создания награды/туши: ' + errorText,
      'MOB_KILLED_SERVER_ERROR',
      {
        mobId: mob.id,
        mobCode: mob.templateCode,
        characterId: player.characterId,
        mapId: state.mapId
      }
    );
  }
  if (djangoResponse) {
    logger.info(
      'mob-killed Django response: drops=%s resources=%s',
      djangoResponse.rewards && djangoResponse.rewards.drops ? djangoResponse.rewards.drops.length : 0,
      djangoResponse.resources ? djangoResponse.resources.length : (
        djangoResponse.rewards && djangoResponse.rewards.resources ? djangoResponse.rewards.resources.length : 0
      )
    );
  }
  var deathPayload = {
    mobId: mob.id,
    killerUserId: player.userId,
    characterId: player.characterId,
    respawnAt: mob.respawnAt,
    rewards: djangoResponse ? summarizeRewardsForRealtime(djangoResponse.rewards) : null
  };

  broadcastJson(dispatcher, logger, OpCode.MobDied, deathPayload, null, null, true, 'MobDied');

  if (djangoResponse && djangoResponse.rewards && djangoResponse.rewards.drops) {
    var drops = djangoResponse.rewards.drops;

    for (var i = 0; i < drops.length; i++) {
      var drop = normalizeDropForWorld(drops[i], state.mapId);
      state.drops[String(drop.dropId)] = drop;
      broadcastJson(dispatcher, logger, OpCode.DropCreated, serializeDrop(drop), null, null, true, 'DropCreated:mob');
    }
  }
  var createdResources = [];

  if (djangoResponse && djangoResponse.resources) {
    createdResources = djangoResponse.resources;
  } else if (djangoResponse && djangoResponse.rewards && djangoResponse.rewards.resources) {
    createdResources = djangoResponse.rewards.resources;
  }

  for (var r = 0; r < createdResources.length; r++) {
    var resource = normalizeResourceForWorld(createdResources[r]);

    if (!resource.id) continue;

    state.resources[String(resource.id)] = resource;

    broadcastJson(
      dispatcher,
      logger,
      OpCode.ResourceState,
      {
        resource: serializeResource(resource),
        source: 'mob_carcass',
        mobId: mob.id,
        mobCode: mob.templateCode,
        killerUserId: player.userId,
        characterId: player.characterId
      },
      null,
      null,
      true,
      'ResourceState:mob-carcass'
    );
  }
}

function findSpawn(state, spawnId) {
  for (var i = 0; i < state.spawnPoints.length; i++) {
    if (String(state.spawnPoints[i].id) === String(spawnId)) return state.spawnPoints[i];
  }

  return null;
}

function markPlayerDead(dispatcher, state, player, payload) {
  if (!player || player.isDead) return;

  var now = Date.now();
  player.hp = 0;
  player.isDead = true;
  player.respawnAt = now + 5000;

  // Пока делаем базовую точку возрождения. Позже сюда можно привязать город/костер/точку карты.
  player.respawnX = 160;
  player.respawnY = 160;

  // Мобы должны сразу потерять цель, чтобы не бить труп.
  for (var id in state.mobs) {
    if (state.mobs[id].targetUserId === player.userId) {
      state.mobs[id].targetUserId = null;
      state.mobs[id].state = 'return';
    }
  }

  broadcastJson(dispatcher, null, OpCode.PlayerDied, {
    targetUserId: player.userId,
    characterId: player.characterId,
    respawnAt: player.respawnAt,
    payload: payload || {}
  }, null, null, true, 'PlayerDied');
}

function updateDeadPlayers(ctx, logger, nk, dispatcher, state) {
  var now = Date.now();

  for (var userId in state.players) {
    var player = state.players[userId];

    if (!player.isDead || !player.respawnAt || now < player.respawnAt) {
      continue;
    }

    var response = applyCharacterResourceDelta(ctx, nk, logger, player, {
      hpDelta: 999999,
      manaDelta: 999999,
      staminaDelta: 999999
    }, 'player_respawn', {
      mapId: state.mapId,
      respawnX: player.respawnX,
      respawnY: player.respawnY
    });

    // Даже если Django временно не ответил, не держим игрока в вечной смерти.
    if (!response) {
      player.hp = Math.max(1, player.maxHp);
      player.mana = player.maxMana;
      player.stamina = player.maxStamina;
    }

    player.isDead = false;
    player.respawnAt = 0;
    player.x = Number(player.respawnX || 160);
    player.y = Number(player.respawnY || 160);
    player.lastInputAt = now;

    broadcastJson(dispatcher, logger, OpCode.PlayerRespawned, {
      targetUserId: player.userId,
      characterId: player.characterId,
      x: player.x,
      y: player.y,
      hp: player.hp,
      maxHp: player.maxHp,
      mana: player.mana,
      maxMana: player.maxMana,
      stamina: player.stamina,
      maxStamina: player.maxStamina,
      stats: serializePlayerResources(player),
      character: null
    }, null, null, true, 'PlayerRespawned');
  }
}

function updateMobAi(ctx, logger, nk, dispatcher, state) {
  var now = Date.now();
  var dt = 0.1;

  for (var id in state.mobs) {
    var mob = state.mobs[id];
    try {
      cleanupEffects(mob, now);

    if (mob.state === 'dead') {
      if (mob.respawnAt && now >= mob.respawnAt) {
        applyInitialMobStatusEffects(mob);
        mob.x = mob.spawnX;
        mob.y = mob.spawnY;
        mob.state = 'idle';
        mob.targetUserId = null;
        mob.respawnAt = 0;
        mob.cooldowns = {};
        mob.shields = [];

        broadcastJson(dispatcher, logger, OpCode.MobRespawned, { mob: serializeMob(mob) }, null, null, true, 'MobRespawned');
      }
      continue;
    }

    if (hasControlEffect(mob, 'stun')) {
      mob.state = 'stunned';
      continue;
    }

    var mobIsSilenced = hasControlEffect(mob, 'silence');

    var target = mob.targetUserId ? state.players[mob.targetUserId] : null;

    if (!isValidMobTarget(mob, target)) {
      target = null;
      mob.targetUserId = null;

      if (!mob.nextAggroScanAt || now >= mob.nextAggroScanAt) {
        target = findClosestPlayer(state, mob, mob.aggroRange);
        mob.targetUserId = target ? target.userId : null;
        mob.nextAggroScanAt = now + (target ? 250 : MOB_AGGRO_SCAN_INTERVAL_MS + Number(mob.aggroScanJitterMs || 0));
      }
    }

    if (!target) {
      // Даже без цели моб может использовать self/ally heal,
      // но под silence любые умения запрещены.
      var idleHeal = mobIsSilenced ? null : chooseMobSkill(state, mob, null, 0, now);
      if (idleHeal && isHealingSkill(idleHeal) && !isMobSkillOnCooldown(mob, idleHeal, now) && (!mob.nextActionAt || now >= mob.nextActionAt)) {
        if (applyMobHealing(dispatcher, state, mob, idleHeal)) {
          payMobSkillCost(mob, idleHeal);
          mob.cooldowns['skill:' + getSkillCode(idleHeal)] = now + getSkillCooldownMs(idleHeal, mob.actionCooldownMs / 1000);
          mob.nextActionAt = now + Math.max(300, getSkillCooldownMs(idleHeal, mob.actionCooldownMs / 1000));
        }
      }

      if (distance(mob.x, mob.y, mob.spawnX, mob.spawnY) > 2) {
        mob.state = 'return';
        moveTowards(mob, mob.spawnX, mob.spawnY, getEffectiveMoveSpeed(mob, mob.speed) * dt * 0.65);
      } else {
        mob.state = 'idle';
      }
      continue;
    }

    if (distance(mob.spawnX, mob.spawnY, target.x, target.y) > mob.leashRange) {
      mob.targetUserId = null;
      mob.state = 'return';
      moveTowards(mob, mob.spawnX, mob.spawnY, getEffectiveMoveSpeed(mob, mob.speed) * dt);
      continue;
    }

    var d = distance(mob.x, mob.y, target.x, target.y);
    var chosenSkill = chooseMobSkill(state, mob, target, d, now);
    var desiredRange = chosenSkill ? getSkillRange(chosenSkill, mob.attackRange) : mob.attackRange;

    if (chosenSkill && (getSkillTargetType(chosenSkill) === 'enemy_area' || getSkillTargetType(chosenSkill) === 'point')) {
      desiredRange += getSkillAreaRadius(chosenSkill, 96);
    }

    if (d > desiredRange) {
      mob.state = 'chase';
      if (!hasControlEffect(mob, 'root')) moveTowards(mob, target.x, target.y, getEffectiveMoveSpeed(mob, mob.speed) * dt);
      continue;
    }

    mob.state = 'attack';

    if (!mob.nextActionAt || now >= mob.nextActionAt) {
      // Silence запрещает любое заклинание/умение, но не базовую атаку — мобу
      // всё ещё нужно как-то взаимодействовать с целью, иначе он застывает.
      if (mobIsSilenced) {
        chosenSkill = null;
      }

      if (chosenSkill && isHealingSkill(chosenSkill) && !isMobSkillOnCooldown(mob, chosenSkill, now)) {
        if (applyMobHealing(dispatcher, state, mob, chosenSkill)) {
          payMobSkillCost(mob, chosenSkill);
          mob.cooldowns['skill:' + getSkillCode(chosenSkill)] = now + getSkillCooldownMs(chosenSkill, mob.actionCooldownMs / 1000);
          mob.nextActionAt = now + Math.max(300, getSkillCooldownMs(chosenSkill, mob.actionCooldownMs / 1000));
        } else {
          mob.nextActionAt = now + 500;
        }

        continue;
      }

      if (chosenSkill && (getSkillTargetType(chosenSkill) === 'enemy_area' || getSkillTargetType(chosenSkill) === 'point')) {
        performMobAreaAttack(ctx, logger, nk, dispatcher, state, mob, target, chosenSkill, now);
        continue;
      }

      if (chosenSkill) {
        performMobSingleSkillAttack(ctx, logger, nk, dispatcher, state, mob, target, chosenSkill, now);
        continue;
      }

      performMobBasicAttack(ctx, logger, nk, dispatcher, state, mob, target, now);
    }
    } catch (e) {
      logger.error('mob AI failed mob=%s template=%s: %s', id, mob ? mob.templateCode : '', (e && (e.stack || e.message)) || String(e));
      if (mob && mob.state !== 'dead') {
        mob.state = 'idle';
        mob.targetUserId = null;
        mob.nextActionAt = now + 1000;
      }
    }
  }
}

function performMobBasicAttack(ctx, logger, nk, dispatcher, state, mob, target, now) {
  var damageResult = calculateMobBasicDamageResult(mob, target);
  applyMobDamageToPlayer(ctx, logger, nk, dispatcher, state, mob, target, damageResult, 'mob_basic_attack', 'mob_hit', now, mob.actionCooldownMs);
}

function performMobSingleSkillAttack(ctx, logger, nk, dispatcher, state, mob, target, skill, now) {
  if (isMobSkillOnCooldown(mob, skill, now)) return;

  var damageResult = calculateMobSkillDamageResult(mob, target, skill);
  damageResult.effectJson = getSkillEffectJson(skill);
  var skillCode = getSkillCode(skill);

  if (!canMobPaySkillCost(mob, skill)) return;

  payMobSkillCost(mob, skill);
  mob.cooldowns['skill:' + skillCode] = now + getSkillCooldownMs(skill, mob.actionCooldownMs / 1000);

  applyMobDamageToPlayer(ctx, logger, nk, dispatcher, state, mob, target, damageResult, skillCode, 'mob_skill_hit', now, getSkillCooldownMs(skill, mob.actionCooldownMs / 1000));
}

function performMobAreaAttack(ctx, logger, nk, dispatcher, state, mob, target, skill, now) {
  if (isMobSkillOnCooldown(mob, skill, now)) return;
  if (!canMobPaySkillCost(mob, skill)) return;

  var skillCode = getSkillCode(skill);
  var radius = getSkillAreaRadius(skill, 96);
  var targets = findPlayersAroundPoint(state, target.x, target.y, radius, true);

  if (!targets.length) return;

  payMobSkillCost(mob, skill);
  mob.cooldowns['skill:' + skillCode] = now + getSkillCooldownMs(skill, mob.actionCooldownMs / 1000);
  mob.nextActionAt = now + getSkillCooldownMs(skill, mob.actionCooldownMs / 1000);

  var hitResults = [];

  for (var i = 0; i < targets.length; i++) {
    var p = targets[i];
    var damageResult = calculateMobSkillDamageResult(mob, p, skill);
    damageResult.effectJson = getSkillEffectJson(skill);
    var result = applyMobDamageToPlayer(ctx, logger, nk, dispatcher, state, mob, p, damageResult, skillCode, 'mob_area_skill_hit', now, 0, true);
    if (result) hitResults.push(result);
  }

  broadcastJson(dispatcher, logger, OpCode.SkillResult, {
    casterMobId: mob.id,
    skillCode: skillCode,
    skillTitle: getSkillTitle(skill),
    resultType: 'damage',
    targetType: 'enemy_area',
    centerX: target.x,
    centerY: target.y,
    radius: radius,
    hits: hitResults
  }, null, null, true, 'SkillResult:mob-area');
}

function applyMobDamageToPlayer(ctx, logger, nk, dispatcher, state, mob, target, damageInput, skillCode, reason, now, cooldownMs, silentSkillResult) {
  var damageResult;

  if (typeof damageInput === 'number') {
    damageResult = {
      damage: Math.max(0, Math.floor(damageInput)),
      rawDamage: Math.max(0, Math.floor(damageInput)),
      damageType: mob.damageType || 'physical',
      defenseUsed: 0,
      resistancePercent: 0,
      isCrit: false,
      isDodged: false
    };
  } else {
    damageResult = damageInput || {};
    damageResult.damage = Math.max(0, Math.floor(Number(damageResult.damage || 0)));
  }

  var shieldResult = damageResult.isDodged ? { damage: 0, absorbed: 0 } : absorbDamageWithShields(target, damageResult.damage);
  var damage = shieldResult.damage;
  damageResult.absorbed = shieldResult.absorbed;
  var djangoResponse = null;
  var statusEffectsToPersist = [];
  var appliedStatusEffects = [];
  var persistedStatusEffects = [];
  var resourcePayload = null;

  if (!damageResult.isDodged) {
    var directAppliedStatusEffects = applySkillEffectsToTarget(target, mob, { skill_code: skillCode, damage_type: damageResult.damageType, effect_json: damageResult.effectJson || {} }, { result: damageResult });
    var mobEffectJson = damageResult.effectJson || {};
    var skillStatusEffects = mobEffectJson.status_effects_on_hit || mobEffectJson.statusEffectsOnHit || [];
    if (!Array.isArray(skillStatusEffects)) skillStatusEffects = skillStatusEffects ? [skillStatusEffects] : [];

    for (var s = 0; s < skillStatusEffects.length; s++) {
      if (skillStatusEffects[s]) statusEffectsToPersist.push(skillStatusEffects[s]);
    }

    if (skillCode === 'mob_basic_attack') {
      var basicStatusEffects = mob.statusEffectsOnBasicAttack || [];
      if (!Array.isArray(basicStatusEffects)) basicStatusEffects = basicStatusEffects ? [basicStatusEffects] : [];
      for (var b = 0; b < basicStatusEffects.length; b++) {
        if (basicStatusEffects[b]) statusEffectsToPersist.push(basicStatusEffects[b]);
      }
    }

    appliedStatusEffects = applySelectedStatusEffectsToTarget(target, mob, statusEffectsToPersist, skillCode);
    if (directAppliedStatusEffects.length) {
      for (var da = 0; da < directAppliedStatusEffects.length; da++) {
        appliedStatusEffects.push(directAppliedStatusEffects[da]);
      }
    }
    persistedStatusEffects = buildAppliedStatusEffectPersistSpecs(statusEffectsToPersist, appliedStatusEffects);
  }

  if (damage > 0) {
    target.hp = Math.max(0, Number(target.hp || 0) - damage);
  }

  if (damage > 0 || persistedStatusEffects.length) {
    resourcePayload = {
      mobId: mob.id,
      mobCode: mob.templateCode,
      skillCode: skillCode,
      damage: damage,
      damageType: damageResult.damageType,
      isCrit: Boolean(damageResult.isCrit),
      isDodged: Boolean(damageResult.isDodged),
      mapId: state.mapId
    };

    if (persistedStatusEffects.length) {
      resourcePayload.status_effects_on_hit = persistedStatusEffects;
      resourcePayload.statusEffectsOnHit = persistedStatusEffects;
      if (skillCode === 'mob_basic_attack') {
        resourcePayload.status_effects_on_basic_attack = persistedStatusEffects;
        resourcePayload.statusEffectsOnBasicAttack = persistedStatusEffects;
      }
      resourcePayload.applied_status_effects = appliedStatusEffects;
      resourcePayload.appliedStatusEffects = appliedStatusEffects;
    }
  }

  if (cooldownMs > 0) {
    mob.nextActionAt = now + cooldownMs;
  }

  var payload = {
    mobId: mob.id,
    targetUserId: target.userId,
    characterId: target.characterId,
    skillCode: skillCode,
    damage: damage,
    hp: target.hp,
    maxHp: target.maxHp,
    stats: serializePlayerResources(target),
    character: null,
    damageType: damageResult.damageType,
    rawDamage: damageResult.rawDamage,
    defenseUsed: damageResult.defenseUsed,
    resistancePercent: damageResult.resistancePercent,
    isCrit: Boolean(damageResult.isCrit),
    isDodged: Boolean(damageResult.isDodged),
    isBlocked: Boolean(damageResult.isBlocked),
    blockAmount: Number(damageResult.blockAmount || 0),
    absorbed: Number(damageResult.absorbed || 0),
    effects: appliedStatusEffects,
    applied_status_effects: appliedStatusEffects,
    appliedStatusEffects: appliedStatusEffects
  };

  broadcastJson(dispatcher, logger, OpCode.PlayerHit, payload, null, null, true, 'PlayerHit:mob');

  if (!silentSkillResult && skillCode && skillCode !== 'mob_basic_attack') {
    broadcastJson(dispatcher, logger, OpCode.SkillResult, {
      casterMobId: mob.id,
      skillCode: skillCode,
      resultType: damageResult.isDodged ? 'dodge' : 'damage',
      targetType: 'enemy_single',
      hits: [payload],
      centerX: target.x,
      centerY: target.y,
      radius: 0
    }, null, null, true, 'SkillResult:mob-single');
  }

  if (target.hp <= 0) {
    markPlayerDead(dispatcher, state, target, {
      mobId: mob.id,
      mobCode: mob.templateCode,
      skillCode: skillCode,
      damage: damage,
      damageType: damageResult.damageType
    });
  }

  if (resourcePayload) {
    djangoResponse = applyCharacterResourceDelta(ctx, nk, logger, target, {
      hpDelta: -damage
    }, reason || 'mob_hit', resourcePayload);
  }

  return payload;
}



function isValidMobTarget(mob, target) {
  if (!target) return false;
  if (target.isDead || target.hp <= 0) return false;

  var age = Date.now() - Number(target.lastInputAt || 0);
  if (age > 15000) return false;

  var leashDx = Number(mob.spawnX || 0) - Number(target.x || 0);
  var leashDy = Number(mob.spawnY || 0) - Number(target.y || 0);
  var leashRange = Number(mob.leashRange || 0);
  if (leashDx * leashDx + leashDy * leashDy > leashRange * leashRange) return false;

  return true;
}

function findClosestPlayer(state, mob, maxDistance) {
  var best = null;
  var bestD = maxDistance * maxDistance;
  var mobX = Number(mob.x || 0);
  var mobY = Number(mob.y || 0);

  for (var userId in state.players) {
    var p = state.players[userId];
    if (p.isDead || p.hp <= 0) continue;

    var age = Date.now() - Number(p.lastInputAt || 0);
    if (age > 15000) continue;

    var dx = mobX - Number(p.x || 0);
    var dy = mobY - Number(p.y || 0);
    var d = dx * dx + dy * dy;
    if (d <= bestD) {
      best = p;
      bestD = d;
    }
  }

  return best;
}

function findClosestMobToPlayer(state, player, maxDistance) {
  var best = null;
  var bestD = maxDistance;

  for (var id in state.mobs) {
    var mob = state.mobs[id];
    if (mob.state === 'dead' || mob.hp <= 0) continue;
    if (player.isDead || player.hp <= 0) continue;

    var d = distance(player.x, player.y, mob.x, mob.y);
    if (d <= bestD) {
      best = mob;
      bestD = d;
    }
  }

  return best;
}

function findClosestAliveMobToPoint(state, x, y, maxDistance) {
  var best = null;
  var bestD = maxDistance;

  for (var id in state.mobs) {
    var mob = state.mobs[id];
    if (!mob || mob.state === 'dead' || mob.hp <= 0) continue;

    var d = distance(x, y, mob.x, mob.y);
    if (d <= bestD) {
      best = mob;
      bestD = d;
    }
  }

  return best;
}

function findAliveMobInAttackArc(state, player, aimAngle, range, halfArcDegrees) {
  if (!isFinite(Number(aimAngle))) return null;

  var halfArc = Math.PI / 180 * Number(halfArcDegrees || 44);
  var best = null;
  var bestScore = Number.POSITIVE_INFINITY;

  for (var id in state.mobs) {
    var mob = state.mobs[id];
    if (!mob || mob.state === 'dead' || mob.hp <= 0) continue;

    var d = distance(player.x, player.y, mob.x, mob.y);
    if (d > range) continue;

    var mobAngle = Math.atan2(mob.y - player.y, mob.x - player.x);
    var angleDelta = Math.abs(wrapAngle(mobAngle - aimAngle));
    if (angleDelta > halfArc) continue;

    var score = angleDelta * 1000 + d;
    if (score < bestScore) {
      best = mob;
      bestScore = score;
    }
  }

  return best;
}

function wrapAngle(angle) {
  while (angle <= -Math.PI) angle += Math.PI * 2;
  while (angle > Math.PI) angle -= Math.PI * 2;
  return angle;
}

function moveTowards(obj, tx, ty, step) {
  var dx = tx - obj.x;
  var dy = ty - obj.y;
  var d = Math.sqrt(dx * dx + dy * dy);

  if (d <= 0.0001) return;

  var s = Math.min(step, d);

  obj.x += dx / d * s;
  obj.y += dy / d * s;
}

function handlePickupDrop(ctx, logger, nk, dispatcher, state, player, payload) {
  if (player.isDead || player.hp <= 0) return;

  var dropId = String(payload.dropId || payload.drop_id || '');
  if (!dropId) return;

  var drop = state.drops[dropId];
  if (!drop) return;

  if (distance(player.x, player.y, drop.x, drop.y) > 72) return;

  try {
    var response = httpPostJson(ctx, nk, logger, '/api/nakama/world-drop-pickup/', {
      characterId: player.characterId,
      dropId: dropId,
      mapId: state.mapId
    });

    delete state.drops[dropId];

    broadcastJson(dispatcher, logger, OpCode.DropPicked, {
      dropId: dropId,
      pickerUserId: player.userId,
      characterId: player.characterId,
      pickedItemId: response.pickedItemId
    }, null, null, true, 'DropPicked');
  } catch (e) {
    logger.error('pickup failed: %s', e.message || String(e));
  }
}

function compactGatherResultForRealtime(gather) {
  gather = gather || {};

  return {
    ok: Boolean(gather.ok),
    error: gather.error || '',
    depleted: Boolean(gather.depleted),
    resource_id: gather.resource_id || gather.resourceId || '',
    resourceId: gather.resourceId || gather.resource_id || '',
    current_hp: gather.current_hp != null ? gather.current_hp : gather.currentHp,
    currentHp: gather.currentHp != null ? gather.currentHp : gather.current_hp,
    max_hp: gather.max_hp != null ? gather.max_hp : gather.maxHp,
    maxHp: gather.maxHp != null ? gather.maxHp : gather.max_hp,
    old_hp: gather.old_hp != null ? gather.old_hp : gather.oldHp,
    oldHp: gather.oldHp != null ? gather.oldHp : gather.old_hp,
    new_hp: gather.new_hp != null ? gather.new_hp : gather.newHp,
    newHp: gather.newHp != null ? gather.newHp : gather.new_hp,
    damage_done: gather.damage_done != null ? gather.damage_done : gather.damageDone,
    damageDone: gather.damageDone != null ? gather.damageDone : gather.damage_done,
    drop_item_code: gather.drop_item_code || gather.dropItemCode || '',
    dropItemCode: gather.dropItemCode || gather.drop_item_code || '',
    quantity: Number(gather.quantity || 0),
    world_drop_ids: Array.isArray(gather.world_drop_ids) ? gather.world_drop_ids : (Array.isArray(gather.worldDropIds) ? gather.worldDropIds : []),
    worldDropIds: Array.isArray(gather.worldDropIds) ? gather.worldDropIds : (Array.isArray(gather.world_drop_ids) ? gather.world_drop_ids : []),
    is_one_time_resource: Boolean(gather.is_one_time_resource || gather.isOneTimeResource),
    isOneTimeResource: Boolean(gather.isOneTimeResource || gather.is_one_time_resource),
    profession_xp_result: gather.profession_xp_result || gather.professionXpResult || null,
    professionXpResult: gather.professionXpResult || gather.profession_xp_result || null,
    respawn_at: gather.respawn_at || gather.respawnAt || null,
    respawnAt: gather.respawnAt || gather.respawn_at || null
  };
}

function handleGatherResource(ctx, logger, nk, dispatcher, state, player, payload) {
  logger.info('GATHER_RESOURCE received: player=%s character=%s payload=%s', player.userId, player.characterId, JSON.stringify(payload || {}));

  if (player.isDead || player.hp <= 0) return;

  var now = Date.now();

  if (player.nextGatherAt && player.nextGatherAt > now) {
    sendErrorToPlayer(dispatcher, state, player, 'Добыча ещё не готова.', 'GATHER_COOLDOWN', {
      remainingMs: player.nextGatherAt - now
    });
    return;
  }

  var resourceId = String(
    payload.resourceInstanceId ||
    payload.resource_instance_id ||
    payload.resourceId ||
    payload.resource_id ||
    payload.id ||
    ''
  );

  var resource = resourceId ? state.resources[resourceId] : null;

  if (!resource || !isResourceAlive(resource)) {
    resource = findClosestAliveResource(state, player, GATHER_RADIUS);
  }

  if (!resource || !isResourceAlive(resource)) {
    resource = findClosestAliveResourceByType(
      state,
      player,
      FISHING_GATHER_RADIUS,
      'FISHING'
    );
  }

  if (!resource || !isResourceAlive(resource)) {
    sendErrorToPlayer(dispatcher, state, player, 'Рядом нет доступного ресурса.', 'NO_RESOURCE_NEARBY', {});
    return;
  }

  var d = distance(player.x, player.y, resource.x, resource.y);
  var allowedGatherRadius = getGatherRadiusForResource(resource);

  if (d > allowedGatherRadius) {
    sendErrorToPlayer(dispatcher, state, player, 'Ты слишком далеко от ресурса.', 'RESOURCE_TOO_FAR', {
      distance: d,
      allowedDistance: allowedGatherRadius,
      resourceType: resource.resourceType
    });
    return;
  }

  player.nextGatherAt = now + 850;

  var djangoResponse = null;
  logger.info('GATHER_RESOURCE call Django: resource=%s instanceId=%s distance=%s', resource.id, resource.instanceId, d);
  logger.info(
    'GATHER_RESOURCE call Django: character=%s resourceId=%s instanceId=%s map=%s distance=%s',
    player.characterId,
    resource.id,
    resource.instanceId,
    state.mapId,
    d
  );
  try {
    djangoResponse = httpPostJson(ctx, nk, logger, '/api/nakama/resource-gather/', {
      characterId: player.characterId,
      resourceInstanceId: resource.instanceId || resource.id,
      mapId: state.mapId,
      matchId: state.matchId || ('dynamic_world:' + state.mapId),
      x: player.x,
      y: player.y
    });
  } catch (e) {
    var errorText = e.message || String(e);

    logger.error('resource-gather Django callback failed: %s', errorText);

    sendErrorToPlayer(
      dispatcher,
      state,
      player,
      'Ошибка добычи ресурса: ' + errorText,
      'GATHER_SERVER_ERROR',
      {
        error: errorText,
        resourceId: resource ? resource.id : '',
        resourceInstanceId: resource ? resource.instanceId : 0,
        characterId: player.characterId,
        mapId: state.mapId
      }
    );

    return;
  }
  logger.info('GATHER_RESOURCE Django response: %s', JSON.stringify(djangoResponse || {}));
  var gatherResult = djangoResponse.gather || {};

  if (djangoResponse.character) {
    applyCharacterPayloadToPlayer(player, djangoResponse.character);
  }

  if (djangoResponse.resource) {
    var updatedResource = normalizeResourceForWorld(djangoResponse.resource);
    if (updatedResource.id) {
      state.resources[updatedResource.id] = updatedResource;
      resource = updatedResource;
    }
  }

  if (!gatherResult.ok) {
    sendErrorToPlayer(
      dispatcher,
      state,
      player,
      String(gatherResult.error || 'Не удалось добыть ресурс.'),
      String(gatherResult.error || 'GATHER_FAILED'),
      gatherResult
    );

    broadcastJson(dispatcher, logger, OpCode.ResourceState, {
      resource: serializeResource(resource),
      gather: compactGatherResultForRealtime(gatherResult),
      gathererUserId: player.userId,
      characterId: player.characterId
    }, null, null, true, 'ResourceState:gather-failed');

    return;
  }

  var payloadOut = {
    resource: serializeResource(resource),
    gather: compactGatherResultForRealtime(gatherResult),
    gathererUserId: player.userId,
    characterId: player.characterId
  };

  broadcastJson(dispatcher, logger, OpCode.ResourceState, payloadOut, null, null, true, 'ResourceState:gather');

  if (gatherResult.depleted) {
    broadcastJson(dispatcher, logger, OpCode.ResourceDepleted, payloadOut, null, null, true, 'ResourceDepleted');

    var drops = gatherResult.drops || [];

    for (var i = 0; i < drops.length; i++) {
      var drop = normalizeDropForWorld(drops[i], state.mapId);

      if (!drop.dropId) continue;

      state.drops[String(drop.dropId)] = drop;

      broadcastJson(dispatcher, logger, OpCode.DropCreated, serializeDrop(drop), null, null, true, 'DropCreated:resource');
    }
  }
}

function updateResources(ctx, logger, nk, dispatcher, state) {
  var now = Date.now();

  if (state.nextResourceRefreshAt && now < state.nextResourceRefreshAt) {
    return;
  }

  state.nextResourceRefreshAt = now + 3000;

  var freshResources = null;

  try {
    freshResources = loadResourcesFromDjango(ctx, nk, logger, state.mapId);
  } catch (e) {
    logger.error('resources refresh failed: %s', e.message || String(e));
    return;
  }

  for (var id in freshResources) {
    var oldResource = state.resources[id];
    var newResource = freshResources[id];

    state.resources[id] = newResource;

    if (
      oldResource &&
      oldResource.status !== 'ALIVE' &&
      newResource.status === 'ALIVE'
    ) {
      broadcastJson(dispatcher, logger, OpCode.ResourceRespawned, {
        resource: serializeResource(newResource)
      }, null, null, true, 'ResourceRespawned');
    }
  }

  for (var oldId in state.resources) {
    if (!freshResources[oldId]) {
      var oldResource = state.resources[oldId];
      var oldPayload = oldResource && oldResource.payload ? oldResource.payload : {};

      if (
        oldResource &&
        oldResource.status === 'ALIVE' &&
        oldPayload.one_time
      ) {
        continue;
      }

      delete state.resources[oldId];
    }
  }
}


function handleExternalDropCreated(dispatcher, state, payload) {
  var drop = payload && (payload.drop || payload);
  if (!drop) return;
  drop = normalizeDropForWorld(drop, state.mapId);
  if (!drop.dropId) return;
  if (drop.mapId && drop.mapId !== state.mapId) return;

  state.drops[String(drop.dropId)] = drop;

  broadcastJson(dispatcher, null, OpCode.DropCreated, serializeDrop(drop), null, null, true, 'DropCreated:external');
}


function normalizeDropForWorld(drop, mapId) {
  drop = drop || {};
  var id = drop.dropId || drop.drop_id || drop.id;
  var item = drop.item || {};
  var djangoItem = item.djangoItem || item.django_item || {};
  var code = item.itemId || item.item_id || item.code || djangoItem.code || drop.itemCode || drop.item_code || '';
  var title = item.title || djangoItem.title || code || 'Предмет';
  var spriteKey = item.spriteKey || item.sprite_key || djangoItem.sprite_key || djangoItem.spriteKey || '';

  return {
    id: String(id || ''),
    dropId: String(id || ''),
    mapId: String(drop.mapId || drop.map_id || mapId || 'default'),
    x: Number(drop.x || 0),
    y: Number(drop.y || 0),
    quantity: Number(drop.quantity || item.quantity || 1),
    createdAt: drop.createdAt || drop.created_at || null,
    ownerUserId: drop.ownerUserId || drop.owner_user_id || '',
    item: {
      itemId: String(code || ''),
      code: String(code || ''),
      quantity: Number(drop.quantity || item.quantity || 1),
      title: limitString(title, 80),
      icon: limitString(item.icon || djangoItem.icon || '', 240),
      spriteKey: limitString(spriteKey, 120),
      sprite_key: limitString(spriteKey, 120),
      rarity: String(item.rarity || djangoItem.rarity || ''),
      djangoItem: {
        code: String(code || ''),
        title: limitString(title, 80),
        icon: limitString(item.icon || djangoItem.icon || '', 240),
        sprite_key: limitString(spriteKey, 120),
        rarity: String(item.rarity || djangoItem.rarity || '')
      }
    }
  };
}

function serializeDrop(drop) {
  return normalizeDropForWorld(drop, drop && drop.mapId);
}

function snapshotState(state, includeStatic, viewer, limits) {
  includeStatic = includeStatic !== false;
  limits = limits || {};
  var mobLimit = Number(limits.mobLimit || WORLD_SNAPSHOT_MAX_MOBS);
  var staticLimit = Number(limits.staticLimit || WORLD_SNAPSHOT_MAX_STATIC);
  var playerLimit = Number(limits.playerLimit || WORLD_SNAPSHOT_MAX_PLAYERS);
  var mobRadius = Number(limits.mobRadius || WORLD_SNAPSHOT_MOB_RADIUS);
  var staticRadius = Number(limits.staticRadius || WORLD_SNAPSHOT_STATIC_RADIUS);
  var playerRadius = Number(limits.playerRadius || WORLD_SNAPSHOT_PLAYER_RADIUS);

  var players = collectNearbySerialized(
    state.players,
    viewer,
    playerRadius,
    playerLimit,
    serializePlayer
  );

  var mobs = collectNearbySerialized(
    state.mobs,
    viewer,
    mobRadius,
    mobLimit,
    serializeMob,
    function (mob) {
      return !viewer || mob.targetUserId === viewer.userId || mob.state !== 'dead' || Number(mob.respawnAt || 0) > 0;
    }
  );

  var snapshot = {
    mapId: state.mapId,
    serverTime: Date.now(),
    players: players,
    mobs: mobs
  };

  if (includeStatic) {
    snapshot.resources = collectNearbySerialized(
      state.resources,
      viewer,
      staticRadius,
      staticLimit,
      serializeResource
    );
    snapshot.stations = collectNearbySerialized(
      state.stations,
      viewer,
      staticRadius,
      staticLimit,
      serializeCraftingStation
    );
    snapshot.rifts = collectNearbySerialized(
      state.rifts,
      viewer,
      WORLD_SNAPSHOT_RIFT_RADIUS,
      staticLimit,
      serializeRift
    );
    snapshot.drops = collectNearbySerialized(
      state.drops,
      viewer,
      staticRadius,
      staticLimit,
      serializeDrop
    );
  }

  return snapshot;
}

function collectNearbySerialized(source, viewer, radius, limit, serializer, predicate) {
  var rows = [];
  radius = Math.max(1, Number(radius || 1));
  limit = Math.max(1, Number(limit || 9999));
  var radiusSq = radius * radius;
  var hasViewer = viewer && isFinite(Number(viewer.x)) && isFinite(Number(viewer.y));

  for (var id in source || {}) {
    var item = source[id];
    if (!item) continue;
    if (predicate && !predicate(item)) continue;

    var dx = Number(item.x || 0) - Number(hasViewer ? viewer.x : item.x || 0);
    var dy = Number(item.y || 0) - Number(hasViewer ? viewer.y : item.y || 0);
    var distSq = hasViewer ? dx * dx + dy * dy : 0;

    if (hasViewer && distSq > radiusSq) continue;
    rows.push({ distSq: distSq, item: item });
  }

  rows.sort(function (a, b) {
    return a.distSq - b.distSq;
  });

  var result = [];
  for (var i = 0; i < rows.length && i < limit; i++) {
    result.push(serializer(rows[i].item));
  }

  return result;
}

function broadcastWorldSnapshots(dispatcher, logger, state, includeStatic, presences, reliable) {
  var targets = presences || [];
  if (!presences) {
    for (var userId in state.presences || {}) {
      if (state.presences[userId]) targets.push(state.presences[userId]);
    }
  }

  for (var i = 0; i < targets.length; i++) {
    var presence = targets[i];
    var uid = presenceUserId(presence);
    var viewer = uid ? state.players[uid] : null;

    var attempts = includeStatic ? [
      { includeStatic: true, limits: {}, label: 'WorldSnapshot:near-static' },
      { includeStatic: false, limits: {}, label: 'WorldSnapshot:dynamic-fallback' },
      { includeStatic: false, limits: { mobLimit: WORLD_SNAPSHOT_FALLBACK_MOBS }, label: 'WorldSnapshot:dynamic-fallback-35' },
      { includeStatic: false, limits: { mobLimit: WORLD_SNAPSHOT_MIN_MOBS }, label: 'WorldSnapshot:dynamic-min' }
    ] : [
      { includeStatic: false, limits: {}, label: 'WorldSnapshot:near-dynamic' },
      { includeStatic: false, limits: { mobLimit: WORLD_SNAPSHOT_FALLBACK_MOBS }, label: 'WorldSnapshot:dynamic-fallback-35' },
      { includeStatic: false, limits: { mobLimit: WORLD_SNAPSHOT_MIN_MOBS }, label: 'WorldSnapshot:dynamic-min' }
    ];

    var sent = false;
    for (var a = 0; a < attempts.length; a++) {
      sent = broadcastJson(
        dispatcher,
        logger,
        OpCode.WorldSnapshot,
        snapshotState(state, attempts[a].includeStatic, viewer, attempts[a].limits),
        presence ? [presence] : null,
        null,
        reliable,
        attempts[a].label
      );
      if (sent) break;
    }

    if (!sent) {
      broadcastJson(dispatcher, logger, OpCode.WorldSnapshot, {
        mapId: state.mapId,
        serverTime: Date.now(),
        players: viewer ? [serializePlayer(viewer)] : [],
        mobs: []
      }, presence ? [presence] : null, null, reliable, 'WorldSnapshot:minimal');
    }
  }
}

function serializeCompactAppearance(appearance) {
  if (!appearance || typeof appearance !== 'object') return null;

  return {
    code: String(appearance.code || ''),
    title: String(appearance.title || appearance.code || ''),
    previewImage: String(appearance.previewImage || appearance.preview_image || ''),
    preview_image: String(appearance.preview_image || appearance.previewImage || ''),
    atlasKey: String(appearance.atlasKey || appearance.atlas_key || ''),
    atlas_key: String(appearance.atlas_key || appearance.atlasKey || ''),
    atlasBasePath: String(appearance.atlasBasePath || appearance.atlas_base_path || ''),
    atlas_base_path: String(appearance.atlas_base_path || appearance.atlasBasePath || ''),
    atlasJson: String(appearance.atlasJson || appearance.atlas_json || ''),
    atlas_json: String(appearance.atlas_json || appearance.atlasJson || ''),
    defaultFrame: String(appearance.defaultFrame || appearance.default_frame || ''),
    default_frame: String(appearance.default_frame || appearance.defaultFrame || ''),
    animations: appearance.animations || appearance.animationsJson || appearance.animations_json || {},
    animationsJson: appearance.animationsJson || appearance.animations || appearance.animations_json || {},
    animations_json: appearance.animations_json || appearance.animations || appearance.animationsJson || {},
    width: Number(appearance.width || 32),
    height: Number(appearance.height || 32)
  };
}

function serializeCompactParty(party) {
  if (!party || typeof party !== 'object') return null;

  var members = [];
  var rawMembers = party.members || [];
  if (Array.isArray(rawMembers)) {
    for (var i = 0; i < rawMembers.length && i < 12; i++) {
      var member = rawMembers[i] || {};
      members.push({
        id: Number(member.id || member.characterId || member.character_id || 0),
        characterId: Number(member.characterId || member.character_id || member.id || 0),
        character_id: Number(member.character_id || member.characterId || member.id || 0),
        userId: String(member.userId || member.user_id || ''),
        user_id: String(member.user_id || member.userId || ''),
        username: String(member.username || member.name || ''),
        name: String(member.name || member.username || ''),
        online: Boolean(member.online)
      });
    }
  }

  return {
    id: Number(party.id || party.partyId || party.party_id || 0),
    partyId: Number(party.partyId || party.party_id || party.id || 0),
    party_id: Number(party.party_id || party.partyId || party.id || 0),
    leaderCharacterId: Number(party.leaderCharacterId || party.leader_character_id || party.leaderId || 0),
    leader_character_id: Number(party.leader_character_id || party.leaderCharacterId || party.leaderId || 0),
    leaderId: Number(party.leaderId || party.leaderCharacterId || party.leader_character_id || 0),
    members: members
  };
}

function serializePlayer(p) {
  var activeStatusEffects = serializeCompactStatusEffects(p.activeStatusEffects || []);
  var equippedStatusEffects = serializeCompactStatusEffects(p.equippedStatusEffects || []);

  return {
    userId: p.userId,
    sessionId: p.sessionId || '',
    username: p.username,
    characterId: p.characterId,
    name: p.name,
    level: Number(p.level || (p.stats && p.stats.level) || 1),
    
    partyId: Number(p.partyId || 0),
    party: serializeCompactParty(p.party),
    partyLeaderCharacterId: Number(p.partyLeaderCharacterId || 0),
    partyMemberCharacterIds: p.partyMemberCharacterIds || [],

    appearance: serializeCompactAppearance(p.appearance),
    appearanceCode: p.appearanceCode || '',
    atlasKey: p.atlasKey || '',
    atlasBasePath: p.atlasBasePath || '',
    atlasJson: p.atlasJson || '',
    defaultFrame: p.defaultFrame || 'avatar1.png',

    x: p.x,
    y: p.y,

    hp: p.hp,
    maxHp: p.maxHp,

    mana: p.mana,
    maxMana: p.maxMana,

    stamina: p.stamina,
    maxStamina: p.maxStamina,

    isDead: !!p.isDead,
    respawnAt: Number(p.respawnAt || 0),

    pvpEnabled: Boolean(p.pvpEnabled),
    pvpForced: Boolean(p.pvpForced),
    pvpCriminal: Boolean(p.pvpCriminal),
    pvpKills: Number(p.pvpKills || 0),
    pvpDeaths: Number(p.pvpDeaths || 0),

    activeStatusEffects: activeStatusEffects,
    active_status_effects: activeStatusEffects,
    equippedStatusEffects: equippedStatusEffects,
    equipped_status_effects: equippedStatusEffects,
    effects: serializeEffects(p),
    shields: serializeShields(p)
  };
}

function serializeCompactStatusEffects(effects) {
  var result = [];
  if (!Array.isArray(effects)) return result;

  for (var i = 0; i < effects.length; i++) {
    var effect = effects[i] || {};
    var template = effect.template || effect.effect || {};
    var code = String(effect.code || effect.status_effect_code || effect.statusEffectCode || template.code || '');
    if (!code) continue;

    var title = String(effect.title || template.title || code);
    var effectType = String(effect.effect_type || effect.effectType || template.effect_type || template.effectType || 'buff');
    var visual = serializeCompactVisualJson(effect.visual_json || effect.visualJson || template.visual_json || template.visualJson || {});
    var icon = effect.icon || template.icon || '';

    result.push({
      id: effect.id || '',
      code: code,
      status_effect_code: code,
      statusEffectCode: code,
      title: title,
      effect_type: effectType,
      effectType: effectType,
      level: Math.max(1, Number(effect.level || 1)),
      stack_count: Math.max(1, Number(effect.stack_count || effect.stackCount || 1)),
      stackCount: Math.max(1, Number(effect.stack_count || effect.stackCount || 1)),
      source: String(effect.source || ''),
      expires_at: effect.expires_at || effect.expiresAt || null,
      expiresAt: effect.expires_at || effect.expiresAt || null,
      remaining_ms: effect.remaining_ms != null ? effect.remaining_ms : effect.remainingMs,
      remainingMs: effect.remaining_ms != null ? effect.remaining_ms : effect.remainingMs,
      duration_seconds: effect.duration_seconds != null ? effect.duration_seconds : effect.durationSeconds,
      durationSeconds: effect.duration_seconds != null ? effect.duration_seconds : effect.durationSeconds,
      icon: icon,
      visual_json: visual,
      visualJson: visual
    });
  }

  return result;
}

function serializeCompactVisualJson(visual) {
  visual = visual || {};
  return {
    color: visual.color || '',
    particle: Boolean(visual.particle),
    aura: Boolean(visual.aura),
    trail: Boolean(visual.trail),
    ring: Boolean(visual.ring)
  };
}

function compactStatusEffectRecord(value, depth) {
  if (value == null) return value;
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return value;
  depth = Number(depth || 0);
  if (depth >= 3) return null;

  if (Array.isArray(value)) {
    var arr = [];
    for (var a = 0; a < value.length && a < 12; a++) {
      var compactItem = compactStatusEffectRecord(value[a], depth + 1);
      if (compactItem != null) arr.push(compactItem);
    }
    return arr;
  }

  if (typeof value !== 'object') return null;

  var allowed = {
    dot: true, damage_over_time: true, damageOverTime: true, bleed: true, burn: true, poison: true,
    hot: true, heal_over_time: true, healOverTime: true, healing_over_time: true, healingOverTime: true,
    regen: true, regeneration: true, hp_regen: true, hpRegen: true,
    shield: true, heal: true, instant_heal: true, instantHeal: true,
    buff: true, buffs: true, debuff: true, debuffs: true,
    stats: true, flat_stats: true, flatStats: true, percent_stats: true, percentStats: true,
    power: true, amount: true, value: true, hp: true, damage: true, healing: true, per_tick: true, perTick: true,
    damage_type: true, damageType: true, element: true,
    duration_seconds: true, durationSeconds: true, duration_ms: true, durationMs: true,
    tick_seconds: true, tickSeconds: true, tick_ms: true, tickMs: true,
    tick_interval_seconds: true, tickIntervalSeconds: true, tick_interval_ms: true, tickIntervalMs: true,
    max_stacks: true, maxStacks: true, stacks: true,
    slow_percent: true, slowPercent: true, slow_seconds: true, slowSeconds: true,
    stun_seconds: true, stunSeconds: true, root_seconds: true, rootSeconds: true,
    silence_seconds: true, silenceSeconds: true, control: true,
    block_bonus: true, blockBonus: true, code: true, type: true, kind: true,
    target_type: true, targetType: true,
    application_target: true, applicationTarget: true, target_entity: true, targetEntity: true
  };
  var result = {};

  for (var key in value) {
    if (!allowed[key]) continue;
    var compact = compactStatusEffectRecord(value[key], depth + 1);
    if (compact != null) result[key] = compact;
  }

  return result;
}

function serializeCompactStatusEffectSpecs(effects) {
  var result = [];
  if (!Array.isArray(effects)) effects = effects ? [effects] : [];

  for (var i = 0; i < effects.length; i++) {
    var effect = effects[i] || {};
    if (typeof effect === 'string') {
      var builtinSpec = getBuiltinStatusEffectSpec(effect);
      if (builtinSpec) {
        result.push(enrichStatusEffectSpec(builtinSpec));
      } else {
        result.push({ code: effect, status_effect_code: effect, statusEffectCode: effect });
      }
      continue;
    }

    var template = effect.template || effect.effect || {};
    var code = String(effect.code || effect.status_effect_code || effect.statusEffectCode || template.code || '');
    if (!code) continue;
    var effectPayload = compactStatusEffectRecord(firstStatusObject(
      effect.effect_payload_json,
      effect.effectPayloadJson,
      effect.effectPayload,
      template.effect_payload_json,
      template.effectPayloadJson,
      template.effectPayload
    ), 0) || {};
    var statModifiers = compactStatusEffectRecord(firstStatusObject(
      effect.stat_modifiers_json,
      effect.statModifiersJson,
      effect.statModifiers,
      template.stat_modifiers_json,
      template.statModifiersJson,
      template.statModifiers
    ), 0) || {};
    var visual = serializeCompactVisualJson(effect.visual_json || effect.visualJson || template.visual_json || template.visualJson || {});

    result.push({
      code: code,
      status_effect_code: code,
      statusEffectCode: code,
      title: String(effect.title || template.title || code),
      effect_type: String(effect.effect_type || effect.effectType || template.effect_type || template.effectType || ''),
      effectType: String(effect.effectType || effect.effect_type || template.effectType || template.effect_type || ''),
      target_type: String(effect.target_type || effect.targetType || template.target_type || template.targetType || ''),
      targetType: String(effect.targetType || effect.target_type || template.targetType || template.target_type || ''),
      level: Math.max(1, Number(effect.level || 1)),
      max_stacks: Math.max(1, Number(effect.max_stacks || effect.maxStacks || template.max_stacks || template.maxStacks || 1)),
      maxStacks: Math.max(1, Number(effect.max_stacks || effect.maxStacks || template.max_stacks || template.maxStacks || 1)),
      stack_count: Math.max(1, Number(effect.stack_count || effect.stackCount || 1)),
      stackCount: Math.max(1, Number(effect.stack_count || effect.stackCount || 1)),
      proc_chance_percent: effect.proc_chance_percent != null ? effect.proc_chance_percent : effect.procChancePercent,
      procChancePercent: effect.proc_chance_percent != null ? effect.proc_chance_percent : effect.procChancePercent,
      application_target: String(effect.application_target || effect.applicationTarget || effect.target_entity || effect.targetEntity || template.application_target || template.applicationTarget || ''),
      applicationTarget: String(effect.applicationTarget || effect.application_target || effect.targetEntity || effect.target_entity || template.applicationTarget || template.application_target || ''),
      duration_seconds: effect.duration_seconds != null ? effect.duration_seconds : effect.durationSeconds,
      durationSeconds: effect.duration_seconds != null ? effect.duration_seconds : effect.durationSeconds,
      tick_interval_seconds: effect.tick_interval_seconds != null ? effect.tick_interval_seconds : (effect.tickIntervalSeconds != null ? effect.tickIntervalSeconds : template.tick_interval_seconds),
      tickIntervalSeconds: effect.tickIntervalSeconds != null ? effect.tickIntervalSeconds : (effect.tick_interval_seconds != null ? effect.tick_interval_seconds : template.tickIntervalSeconds),
      effect_payload_json: effectPayload,
      effectPayloadJson: effectPayload,
      stat_modifiers_json: statModifiers,
      statModifiersJson: statModifiers,
      visual_json: visual,
      visualJson: visual,
      icon: effect.icon || template.icon || ''
    });
  }

  return result;
}

function serializeCompactEffectJson(effectJson) {
  var result = {};
  effectJson = effectJson || {};

  for (var key in effectJson) {
    if (key === 'status_effects_on_hit' || key === 'statusEffectsOnHit') continue;
    result[key] = effectJson[key];
  }

  var statusEffects = effectJson.status_effects_on_hit || effectJson.statusEffectsOnHit || [];
  var compactStatusEffects = serializeCompactStatusEffectSpecs(statusEffects);
  if (compactStatusEffects.length) {
    result.status_effects_on_hit = compactStatusEffects;
    result.statusEffectsOnHit = compactStatusEffects;
  }

  return result;
}

function serializeCompactSkill(skill) {
  if (!skill) return null;
  var code = getSkillCode(skill);
  if (!code) return null;

  var effectJson = serializeCompactEffectJson(getSkillEffectJson(skill));
  var statusEffects = serializeCompactStatusEffectSpecs(skill.status_effects_on_hit || skill.statusEffectsOnHit || []);

  return {
    slot_number: skill.slot_number || skill.slotNumber || 0,
    slotNumber: skill.slotNumber || skill.slot_number || 0,
    skill_instance_key: getSkillInstanceKey(skill),
    skillInstanceKey: getSkillInstanceKey(skill),
    code: code,
    skill_code: code,
    skillCode: code,
    skill_title: getSkillTitle(skill),
    title: getSkillTitle(skill),
    damage_type: getSkillDamageType(skill),
    damageType: getSkillDamageType(skill),
    target_type: getSkillTargetType(skill),
    targetType: getSkillTargetType(skill),
    scaling_stat: skill.scaling_stat || skill.scalingStat || 'attack_power',
    scalingStat: skill.scalingStat || skill.scaling_stat || 'attack_power',
    power: getSkillPower(skill, 1),
    resource_type: getSkillResourceType(skill),
    resourceType: getSkillResourceType(skill),
    resource_cost: getSkillResourceCost(skill),
    resourceCost: getSkillResourceCost(skill),
    cooldown_seconds: getSkillCooldownMs(skill, 0.8) / 1000,
    cooldownSeconds: getSkillCooldownMs(skill, 0.8) / 1000,
    cast_time_seconds: Number(skill.cast_time_seconds || skill.castTimeSeconds || 0),
    castTimeSeconds: Number(skill.cast_time_seconds || skill.castTimeSeconds || 0),
    range_pixels: getSkillRange(skill, 72),
    rangePixels: getSkillRange(skill, 72),
    area_radius_pixels: skill.area_radius_pixels || skill.areaRadiusPixels || effectJson.area_radius_pixels || effectJson.areaRadiusPixels || 0,
    areaRadiusPixels: skill.areaRadiusPixels || skill.area_radius_pixels || effectJson.areaRadiusPixels || effectJson.area_radius_pixels || 0,
    projectile_speed_pixels: skill.projectile_speed_pixels || skill.projectileSpeedPixels || effectJson.projectile_speed_pixels || effectJson.projectileSpeedPixels || 0,
    projectileSpeedPixels: skill.projectileSpeedPixels || skill.projectile_speed_pixels || effectJson.projectileSpeedPixels || effectJson.projectile_speed_pixels || 0,
    projectile_size_pixels: skill.projectile_size_pixels || skill.projectileSizePixels || effectJson.projectile_size_pixels || effectJson.projectileSizePixels || 0,
    projectileSizePixels: skill.projectileSizePixels || skill.projectile_size_pixels || effectJson.projectileSizePixels || effectJson.projectile_size_pixels || 0,
    effect_json: effectJson,
    effectJson: effectJson,
    status_effects_on_hit: statusEffects,
    statusEffectsOnHit: statusEffects,
    icon: skill.icon || '',
    animation_key: skill.animation_key || skill.animationKey || '',
    animationKey: skill.animation_key || skill.animationKey || '',
    weapon_code: skill.weapon_code || skill.weaponCode || '',
    weaponCode: skill.weaponCode || skill.weapon_code || '',
    weapon_title: skill.weapon_title || skill.weaponTitle || '',
    weaponTitle: skill.weaponTitle || skill.weapon_title || '',
    weapon_type: skill.weapon_type || skill.weaponType || '',
    weaponType: skill.weaponType || skill.weapon_type || '',
    is_ranged: Boolean(skill.is_ranged || skill.isRanged || effectJson.is_ranged || effectJson.isRanged),
    isRanged: Boolean(skill.isRanged || skill.is_ranged || effectJson.isRanged || effectJson.is_ranged),
    source: skill.source || '',
    status_effect_code: skill.status_effect_code || skill.statusEffectCode || '',
    statusEffectCode: skill.statusEffectCode || skill.status_effect_code || '',
    status_effect_id: skill.status_effect_id || skill.statusEffectId || '',
    statusEffectId: skill.statusEffectId || skill.status_effect_id || '',
    status_effect_expires_at: skill.status_effect_expires_at || skill.statusEffectExpiresAt || null,
    statusEffectExpiresAt: skill.statusEffectExpiresAt || skill.status_effect_expires_at || null,
    status_effect_remaining_ms: skill.status_effect_remaining_ms != null ? skill.status_effect_remaining_ms : skill.statusEffectRemainingMs,
    statusEffectRemainingMs: skill.status_effect_remaining_ms != null ? skill.status_effect_remaining_ms : skill.statusEffectRemainingMs
  };
}

function serializeMob(m) {
  return {
    id: m.id,
    spawnId: m.spawnId,
    templateCode: m.templateCode,
    title: m.title,
    rank: m.rank,

    x: m.x,
    y: m.y,

    hp: m.hp,
    maxHp: m.maxHp,
    mana: m.mana,
    maxMana: m.maxMana,
    stamina: m.stamina,
    maxStamina: m.maxStamina,

    state: m.state,
    targetUserId: m.targetUserId,
    respawnAt: m.respawnAt,

    spriteKey: m.spriteKey,
    icon: m.icon,
    animations: m.animationsJson || {},
    animationsJson: m.animationsJson || {},
    animations_json: m.animationsJson || {},
    payload: compactRenderPayload(m.payloadJson, {
      animations: m.animationsJson || {},
      animationsJson: m.animationsJson || {},
      animations_json: m.animationsJson || {}
    }),
    payload_json: compactRenderPayload(m.payloadJson, {
      animations: m.animationsJson || {},
      animationsJson: m.animationsJson || {},
      animations_json: m.animationsJson || {}
    }),
    damageType: m.damageType,
    defense: m.defense,
    resistance: m.resistance,
    critChance: m.critChance,
    dodgeChance: m.dodgeChance,
    mana: m.mana,
    maxMana: m.maxMana,
    stamina: m.stamina,
    maxStamina: m.maxStamina,
    effects: serializeEffects(m),
    shields: serializeShields(m)
  };
}



function serializeEffects(actor) {
  cleanupEffects(actor, Date.now());
  var list = actor && actor.effects ? actor.effects : [];
  var result = [];
  for (var i = 0; i < list.length; i++) {
    var tickMs = Number(list[i].tickMs || list[i].tick_ms || 0);
    result.push({
      code: list[i].code,
      title: list[i].title,
      kind: list[i].kind,
      type: list[i].kind,
      control: list[i].control || '',
      slowPercent: list[i].slowPercent || 0,
      tickPower: Number(list[i].tickPower || list[i].tick_power || list[i].power || 0),
      tick_power: Number(list[i].tickPower || list[i].tick_power || list[i].power || 0),
      tickMs: tickMs,
      tick_ms: tickMs,
      tickIntervalSeconds: tickMs > 0 ? tickMs / 1000 : 0,
      tick_interval_seconds: tickMs > 0 ? tickMs / 1000 : 0,
      expiresAt: list[i].expiresAt || 0,
      stacks: list[i].stacks || 1,
      level: list[i].level || 1,
      effect_payload_json: list[i].effect_payload_json || list[i].effectPayloadJson || {},
      effectPayloadJson: list[i].effect_payload_json || list[i].effectPayloadJson || {}
    });
  }
  return result;
}

function serializeShields(actor) {
  cleanupEffects(actor, Date.now());
  var list = actor && actor.shields ? actor.shields : [];
  var result = [];
  for (var i = 0; i < list.length; i++) {
    result.push({
      code: list[i].code,
      title: list[i].title,
      remaining: Number(list[i].remaining || 0),
      amount: Number(list[i].amount || 0),
      expiresAt: list[i].expiresAt || 0
    });
  }
  return result;
}


function distance(x1, y1, x2, y2) {
  var dx = Number(x1) - Number(x2);
  var dy = Number(y1) - Number(y2);
  return Math.sqrt(dx * dx + dy * dy);
}

function matchTerminate(ctx, logger, nk, dispatcher, tick, state, graceSeconds) {
  return { state: state };
}

function matchSignal(ctx, logger, nk, dispatcher, tick, state, data) {
  return { state: state, data: 'ok' };
}


function rpcJoinRift(ctx, logger, nk, payload) {
  var data = payload ? JSON.parse(payload) : {};
  var riftRunId = Number(data.riftRunId || data.rift_run_id || 0);
  var ticket = String(data.ticket || '');

  logger.info(
    'RPC rpg_join_rift payload=%s riftRunId=%s ticket_len=%s',
    payload || '',
    riftRunId,
    ticket.length
  );

  if (!riftRunId) {
    return JSON.stringify({
      ok: false,
      error: 'riftRunId is required'
    });
  }

  if (!ticket) {
    return JSON.stringify({
      ok: false,
      error: 'rift ticket is required'
    });
  }

  // Важно: проверяем rift ticket ДО создания Nakama match.
  // Иначе запоздавший клиент создает новый rift-match, а потом падает на joinAttempt.
  try {
    httpPostJson(ctx, nk, logger, '/api/nakama/rift-character-bootstrap/', {
      ticket: ticket,
      nakamaUserId: ctx.userId || '',
      riftRunId: riftRunId
    });
  } catch (e) {
    logger.error('RPC rpg_join_rift rejected before matchCreate: %s', e.message || String(e));

    return JSON.stringify({
      ok: false,
      error: e.message || String(e)
    });
  }

  var label = JSON.stringify({ riftRunId: riftRunId });
  var matches = nk.matchList(10, true, label, 0, 200, '');
  var riftMatches = [];

  if (matches && matches.length > 0) {
    for (var i = 0; i < matches.length; i++) {
      var match = matches[i] || {};
      var rawLabel = match.label || '';
      var parsedLabel = {};

      try {
        parsedLabel = rawLabel ? JSON.parse(rawLabel) : {};
      } catch (parseError) {
        parsedLabel = {};
      }

      if (Number(parsedLabel.riftRunId || parsedLabel.rift_run_id || 0) === riftRunId) {
        riftMatches.push(match);
      } else {
        logger.info(
          'RPC rpg_join_rift ignored non-rift-run match matchId=%s label=%s',
          match.matchId || match.match_id || '',
          rawLabel
        );
      }
    }
  }

  var matchId = null;

  if (riftMatches.length > 0) {
    riftMatches.sort(function (a, b) {
      return (b.size || 0) - (a.size || 0);
    });

    matchId = riftMatches[0].matchId || riftMatches[0].match_id;
    logger.info('RPC rpg_join_rift reused matchId=%s riftRunId=%s', matchId, riftRunId);
  } else {
    matchId = nk.matchCreate(RIFT_MODULE_NAME, { riftRunId: riftRunId });
    logger.info('RPC rpg_join_rift created matchId=%s riftRunId=%s', matchId, riftRunId);
  }

  return JSON.stringify({
    ok: true,
    matchId: matchId,
    riftRunId: riftRunId
  });
}

function riftMatchInit(ctx, logger, nk, params) {
  var riftRunId = Number(params && (params.riftRunId || params.rift_run_id) || 0);

  logger.info('RIFT MATCH INIT riftRunId=%s params=%s', riftRunId, JSON.stringify(params || {}));

  if (!riftRunId) {
    throw Error('RIFT MATCH INIT failed: riftRunId is empty.');
  } 

  var bootstrap = httpPostJson(ctx, nk, logger, '/api/nakama/rift-bootstrap/', {
    riftRunId: riftRunId
  });

  logger.info('RIFT BOOTSTRAP response=%s', JSON.stringify(bootstrap || null));

  if (!bootstrap || !bootstrap.mobTemplates) {
    throw Error('RIFT BOOTSTRAP invalid response: ' + JSON.stringify(bootstrap));
  }

  var templates = {};
  for (var i = 0; i < (bootstrap.mobTemplates || []).length; i++) {
    var template = bootstrap.mobTemplates[i];
    templates[template.code] = template;
  }

  var state = {
    riftRunId: riftRunId,
    mapId: 'rift:' + riftRunId,
    emptyTicks: 0,
    tick: 0,

    riftRun: bootstrap.riftRun,
    activeUntilMs: Number(bootstrap.riftRun.activeUntil || 0),

    allowedCharacterIds: bootstrap.allowedCharacterIds || [],

    rooms: bootstrap.rooms || [],
    currentRoom: bootstrap.currentRoom,
    currentRoomIndex: Number((bootstrap.currentRoom && bootstrap.currentRoom.index) || 0),

    mobTemplates: templates,
    mobs: {},

    resources: {},
    stations: {},
    drops: {},

    presences: {},
    players: {},
    pendingPlayers: {},

    actions: [],
    matchId: 'rift:' + riftRunId,

    roomStarted: false,
    roomCompleted: false,
    completed: false,

    debug: {
      playerInputCount: 0,
      lastInputLogAt: 0
    }
  };

  spawnRiftRoomMobs(state);

  return {
    state: state,
    tickRate: 20,
    label: JSON.stringify({ riftRunId: riftRunId })
  };
}

function spawnRiftRoomMobs(state) {
  state.mobs = {};

  var config = (state.currentRoom && state.currentRoom.config) || {};
  var waves = config.enemy_waves || config.enemyWaves || [];

  for (var w = 0; w < waves.length; w++) {
    var wave = waves[w] || {};
    var delay = Number(wave.delay || 0);

    // MVP: delay пока игнорируем, все спавним сразу.
    // Позже можно хранить pendingWaves.
    var spawns = wave.spawns || [];

    for (var s = 0; s < spawns.length; s++) {
      var spawn = spawns[s] || {};
      var mobCode = String(spawn.mob_code || spawn.mobCode || '');
      var template = state.mobTemplates[mobCode];

      if (!template) {
        console.log(
          "RIFT MOB TEMPLATE NOT FOUND",
          "riftRunId=", state.riftRunId,
          "roomIndex=", state.currentRoomIndex,
          "mobCode=", mobCode,
          "available=", Object.keys(state.mobTemplates || {}).join(",")
        );
        continue;
      }

      var count = Math.max(1, Number(spawn.count || 1));

      for (var i = 0; i < count; i++) {
        var mobId = 'rift_room_' + state.currentRoomIndex + '_' + mobCode + '_' + s + '_' + i;

        var fakeSpawn = {
          id: state.currentRoomIndex * 1000 + s * 100 + i,
          code: mobId,
          mob_code: mobCode,
          x: Number(spawn.x || 400) + i * 24,
          y: Number(spawn.y || 300) + i * 24,
          level_override: Number(spawn.level || state.riftRun.level || template.level || 1),
          max_alive: 1
        };

        state.mobs[mobId] = createMobInstance(mobId, fakeSpawn, template);
        state.mobs[mobId].speed = Math.max(45, Number(state.mobs[mobId].speed || 80) * 0.85);
        console.log(
          "RIFT MOB SPAWNED",
          "riftRunId=", state.riftRunId,
          "roomIndex=", state.currentRoomIndex,
          "mobId=", mobId,
          "mobCode=", mobCode,
          "x=", fakeSpawn.x,
          "y=", fakeSpawn.y
        );
      }
    }
  }
}

function riftMatchJoinAttempt(ctx, logger, nk, dispatcher, tick, state, presence, metadata) {
  logger.info(
    'NAKAMA RIFT JOIN ATTEMPT user=%s riftRunId=%s ticket_len=%s',
    presenceUserId(presence),
    state.riftRunId,
    String((metadata && metadata.ticket) || '').length
  );
  try {
    var userId = presenceUserId(presence);
    var ticket = metadata && metadata.ticket;

    if (!userId) {
      return { state: state, accept: false, rejectMessage: 'Missing Nakama user id.' };
    }

    if (!ticket) {
      return { state: state, accept: false, rejectMessage: 'Missing rift ticket.' };
    }

    var bootstrap = httpPostJson(ctx, nk, logger, '/api/nakama/rift-character-bootstrap/', {
      ticket: ticket,
      nakamaUserId: userId,
      riftRunId: state.riftRunId
    });

    state.pendingPlayers[userId] = {
      character: bootstrap.character,
      ticket: ticket,
      x: Number((state.currentRoom && state.currentRoom.config && state.currentRoom.config.player_spawn && state.currentRoom.config.player_spawn.x) || 160),
      y: Number((state.currentRoom && state.currentRoom.config && state.currentRoom.config.player_spawn && state.currentRoom.config.player_spawn.y) || 300)
    };

    return { state: state, accept: true };
  } catch (e) {
    logger.error('Rift join rejected: %s', e.message || String(e));
    return { state: state, accept: false, rejectMessage: e.message || 'Rift join failed.' };
  }
}

function riftMatchJoin(ctx, logger, nk, dispatcher, tick, state, presences) {
  for (var i = 0; i < presences.length; i++) {
    var p = presences[i];
    var userId = presenceUserId(p);
    var pending = state.pendingPlayers[userId];

    if (!userId || !pending) continue;

    state.presences[userId] = p;

    var ch = pending.character;

    state.players[userId] = {
      userId: userId,
      sessionId: presenceSessionId(p),
      username: presenceUsername(p),

      characterId: ch.id,
      name: ch.name,
      level: Number(ch.level || 1),
      appearance: ch.appearance || null,
      appearanceCode: String(ch.appearanceCode || ch.appearance_code || (ch.appearance && ch.appearance.code) || ''),
      atlasKey: String((ch.appearance && (ch.appearance.atlasKey || ch.appearance.atlas_key)) || ''),
      atlasBasePath: String((ch.appearance && (ch.appearance.atlasBasePath || ch.appearance.atlas_base_path)) || ''),
      atlasJson: String((ch.appearance && (ch.appearance.atlasJson || ch.appearance.atlas_json)) || ''),
      defaultFrame: String((ch.appearance && (ch.appearance.defaultFrame || ch.appearance.default_frame)) || 'avatar1.png'),
      ticket: pending.ticket,

      x: pending.x,
      y: pending.y,

      hp: Number(ch.current_hp != null ? ch.current_hp : 1),
      maxHp: Number((ch.stats && ch.stats.max_hp) || ch.current_hp || 1),

      mana: Number(ch.current_mana || 0),
      maxMana: Number((ch.stats && ch.stats.max_mana) || ch.current_mana || 0),

      stamina: Number(ch.current_stamina || 0),
      maxStamina: Number((ch.stats && ch.stats.max_stamina) || ch.current_stamina || 0),

      stats: ch.stats || {},
      activeSkills: normalizePlayerSkills(getCharacterActiveSkillItems(ch)),
      basicAttackProfile: ch.basic_attack_profile || ch.basicAttackProfile || null,
      basicAttackStatusEffectsOnHit: ch.basic_attack_status_effects_on_hit || ch.basicAttackStatusEffectsOnHit || [],
      activeStatusEffects: ch.active_status_effects || ch.activeStatusEffects || [],
      equippedStatusEffects: ch.equipped_status_effects || ch.equippedStatusEffects || [],

      party: ch.party || null,
      partyId: Number(ch.partyId || (ch.party && (ch.party.id || ch.party.partyId)) || 0),
      partyLeaderCharacterId: Number((ch.party && (ch.party.leaderCharacterId || ch.party.leaderId)) || 0),
      partyMemberCharacterIds: extractPartyMemberCharacterIds(ch.party || null),

      cooldowns: {},
      effects: normalizePlayerPersistentRuntimeEffects(ch),
      shields: [],

      lastInputAt: Date.now(),
      inputCount: 0,

      isDead: Number(ch.current_hp != null ? ch.current_hp : 1) <= 0,
      respawnAt: 0,
      respawnX: pending.x,
      respawnY: pending.y,

      pvpEnabled: false,
      pvpForced: false,
      pvpCriminal: false,
      pvpKills: 0,
      pvpDeaths: 0,
      pvpDisablePendingUntil: 0,
      pvpCombatLockUntil: 0
    };

    delete state.pendingPlayers[userId];
  }

  if (!state.roomStarted) {
    state.roomStarted = true;

    try {
      httpPostJson(ctx, nk, logger, '/api/nakama/rift-started/', {
        riftRunId: state.riftRunId,
        matchId: state.matchId
      });
    } catch (e) {
      logger.error('rift-started failed: %s', e.message || String(e));
    }
  }

  broadcastJson(dispatcher, logger, OpCode.RiftSnapshot, riftSnapshotState(state), null, null, true, 'RiftSnapshot:join');

  return { state: state };
}

function riftMatchLeave(ctx, logger, nk, dispatcher, tick, state, presences) {
  for (var i = 0; i < presences.length; i++) {
    var userId = presenceUserId(presences[i]);
    delete state.presences[userId];
    delete state.players[userId];
    delete state.pendingPlayers[userId];
  }

  return { state: state };
}

function riftMatchLoop(ctx, logger, nk, dispatcher, tick, state, messages) {
  state.tick = tick;

  var presenceCount = Object.keys(state.presences).length;

  if (presenceCount === 0) {
    state.emptyTicks += 1;
    if (state.emptyTicks > 600) return null;
  } else {
    state.emptyTicks = 0;
  }

  var nowMs = Date.now();

  if (!state.completed && state.activeUntilMs && nowMs >= state.activeUntilMs) {
    failRiftRun(ctx, logger, nk, dispatcher, state, 'timeout');
    return null;
  }

  for (var i = 0; i < messages.length; i++) {
    var msg = messages[i];
    var sender = messageSender(msg);
    var userId = presenceUserId(sender);

    if (!userId) continue;

    var player = state.players[userId];
    if (!player) continue;

    var payload = {};

    try {
      payload = JSON.parse(decodeData(messageData(msg)));
    } catch (e) {
      payload = {};
    }

    var opCode = messageOpCode(msg);
    logger.info(
      'RIFT MSG op=%s user=%s player=%s x=%s y=%s payload=%s',
      opCode,
      userId,
      player ? player.characterId : 0,
      player ? player.x : 0,
      player ? player.y : 0,
      JSON.stringify(payload || {})
    );
    if (opCode === OpCode.PlayerInput) {
      handlePlayerInput(ctx, logger, nk, state, player, payload);
      continue;
    }

    if (opCode === OpCode.UseSkill) {
      handleUseSkill(ctx, logger, nk, dispatcher, state, player, payload);
      continue;
    }
  }

  updateStatusEffects(ctx, logger, nk, dispatcher, state);
  updateDeadPlayers(ctx, logger, nk, dispatcher, state);
  updateMobAi(ctx, logger, nk, dispatcher, state);

  checkRiftRoomComplete(ctx, logger, nk, dispatcher, state);

  broadcastJson(dispatcher, logger, OpCode.RiftSnapshot, riftSnapshotState(state), null, null, false, 'RiftSnapshot:tick');

  return { state: state };
}

function checkRiftRoomComplete(ctx, logger, nk, dispatcher, state) {
  if (state.roomCompleted || state.completed) return;

  var hasAliveMob = false;

  for (var mobId in state.mobs) {
    var mob = state.mobs[mobId];
    if (mob && mob.state !== 'dead' && Number(mob.hp || 0) > 0) {
      hasAliveMob = true;
      break;
    }
  }

  if (hasAliveMob) return;

  state.roomCompleted = true;

  var response = null;

  try {
    response = httpPostJson(ctx, nk, logger, '/api/nakama/rift-room-complete/', {
      riftRunId: state.riftRunId,
      roomIndex: state.currentRoomIndex
    });
  } catch (e) {
    logger.error('rift-room-complete failed: %s', e.message || String(e));
    return;
  }

  if (response.completed) {
    completeRiftRun(ctx, logger, nk, dispatcher, state);
    return;
  }

  if (response.nextRoom) {
    state.currentRoom = response.nextRoom;
    state.currentRoomIndex = Number(response.nextRoom.index || 0);
    state.roomCompleted = false;
    spawnRiftRoomMobs(state);

    broadcastJson(dispatcher, logger, OpCode.RiftRoomComplete, {
      nextRoom: response.nextRoom,
      riftRunId: state.riftRunId
    }, null, null, true, 'RiftRoomComplete');
  }
}

function completeRiftRun(ctx, logger, nk, dispatcher, state) {
  if (state.completed) return;
  state.completed = true;

  var response = {};

  try {
    response = httpPostJson(ctx, nk, logger, '/api/nakama/rift-complete/', {
      riftRunId: state.riftRunId,
      payload: {
        tick: state.tick,
        players: Object.keys(state.players || {}).map(function (userId) {
          var player = state.players[userId];
          return {
            characterId: player.characterId,
            hp: player.hp,
            deaths: player.deaths || 0
          };
        })
      }
    });
  } catch (e) {
    logger.error('rift-complete failed: %s', e.message || String(e));
  }

  broadcastJson(dispatcher, logger, OpCode.RiftCompleted, {
    riftRunId: state.riftRunId,
    rewards: response.rewards || {}
  }, null, null, true, 'RiftCompleted');
}

function failRiftRun(ctx, logger, nk, dispatcher, state, reason) {
  if (state.completed) return;
  state.completed = true;

  try {
    httpPostJson(ctx, nk, logger, '/api/nakama/rift-failed/', {
      riftRunId: state.riftRunId,
      reason: reason || 'failed'
    });
  } catch (e) {
    logger.error('rift-failed failed: %s', e.message || String(e));
  }

  broadcastJson(dispatcher, logger, OpCode.RiftFailed, {
    riftRunId: state.riftRunId,
    reason: reason || 'failed'
  }, null, null, true, 'RiftFailed');
}

function riftSnapshotState(state) {
  return {
    mapId: state.mapId,
    serverTime: Date.now(),

    riftRun: {
      id: state.riftRunId,
      riftRunId: state.riftRunId,
      level: Number((state.riftRun && state.riftRun.level) || 1),
      rarity: String((state.riftRun && state.riftRun.rarity) || 'common'),
      status: String((state.riftRun && state.riftRun.status) || 'active'),
      currentRoomIndex: state.currentRoomIndex,
      activeUntil: state.activeUntilMs,
      remainingMs: Math.max(0, Number(state.activeUntilMs || 0) - Date.now())
    },

    currentRoom: state.currentRoom,

    players: Object.keys(state.players || {}).map(function (userId) {
      return serializePlayer(state.players[userId]);
    }),

    mobs: Object.keys(state.mobs || {}).map(function (mobId) {
      return serializeMob(state.mobs[mobId]);
    }),

    resources: [],
    stations: [],
    drops: []
  };
}

function riftMatchTerminate(ctx, logger, nk, dispatcher, tick, state, graceSeconds) {
  return { state: state };
}
