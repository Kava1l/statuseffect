/**
 * Status effect runtime helpers for Nakama dynamic world (index.js).
 * Keep in sync with rpg/effect_schema.py and frontend/src/utils/effectSchema.ts
 *
 * Usage in index.js match loop (after other updates):
 *   StatusEffectsRuntime.updateStatusEffects(ctx, logger, nk, dispatcher, state, hooks);
 */

var STATUS_EFFECT_BUILTIN_SPECS = {
  bleeding: {
    code: "bleeding",
    title: "Кровотечение",
    effect_type: "debuff",
    tick_interval_seconds: 1,
    effect_payload_json: {
      dot: {
        code: "bleeding",
        power: 3,
        damage_type: "physical",
        duration_seconds: 9,
        tick_seconds: 1,
        max_stacks: 5,
      },
    },
  },
  burning: {
    code: "burning",
    title: "Горение",
    effect_type: "debuff",
    tick_interval_seconds: 1,
    effect_payload_json: {
      dot: {
        code: "burning",
        power: 4,
        damage_type: "fire",
        duration_seconds: 8,
        tick_seconds: 1,
        max_stacks: 5,
      },
    },
  },
  poisoned: {
    code: "poisoned",
    title: "Отравление",
    effect_type: "debuff",
    tick_interval_seconds: 1.5,
    effect_payload_json: {
      dot: {
        code: "poisoned",
        power: 3,
        damage_type: "poison",
        duration_seconds: 12,
        tick_seconds: 1.5,
        max_stacks: 4,
      },
    },
  },
};

var DOT_SECTION_KEYS = ["dot", "damage_over_time", "damageOverTime", "bleed", "burn", "poison"];
var HOT_SECTION_KEYS = [
  "hot",
  "heal_over_time",
  "healOverTime",
  "healing_over_time",
  "healingOverTime",
  "regen",
  "regeneration",
  "hp_regen",
  "hpRegen",
];

function coerceNumber(value, fallback) {
  if (value === null || value === undefined || value === "") return fallback || 0;
  var n = Number(value);
  return isFinite(n) ? n : fallback || 0;
}

function firstValue(source, keys) {
  if (!source || typeof source !== "object") return undefined;
  for (var i = 0; i < keys.length; i++) {
    var key = keys[i];
    if (source[key] !== null && source[key] !== undefined && source[key] !== "") {
      return source[key];
    }
  }
  return undefined;
}

function getEffectCode(spec) {
  if (!spec) return "";
  if (typeof spec === "string") return String(spec).trim();
  var direct = String(
    firstValue(spec, ["status_effect_code", "statusEffectCode", "effect_code", "effectCode", "code"]) || ""
  ).trim();
  return direct;
}

function getStatusPayloadSection(payload, keys) {
  payload = payload || {};
  for (var i = 0; i < keys.length; i++) {
    var section = payload[keys[i]];
    if (section && typeof section === "object" && !Array.isArray(section)) return section;
    if (section !== null && section !== undefined && section !== "" && typeof section !== "object") {
      return { power: section, code: keys[i] };
    }
  }
  return {};
}

function amountFromSection(section) {
  if (!section) return 0;
  var keys = ["power", "amount", "value", "damage", "hp", "healing", "per_tick", "perTick"];
  for (var i = 0; i < keys.length; i++) {
    var amount = coerceNumber(section[keys[i]], 0);
    if (amount > 0) return amount;
  }
  return 0;
}

function resolveEffectPayload(spec) {
  if (!spec || typeof spec !== "object") return {};
  var nestedPayload = spec.payload && typeof spec.payload === "object" ? spec.payload : {};
  var statusEffect =
    nestedPayload.statusEffect && typeof nestedPayload.statusEffect === "object"
      ? nestedPayload.statusEffect
      : null;
  var template = spec.template && typeof spec.template === "object" ? spec.template : null;
  var effectTemplate = spec.effect && typeof spec.effect === "object" ? spec.effect : null;
  var candidates = [
    spec.effect_payload_json,
    spec.effectPayloadJson,
    spec.effectPayload,
    statusEffect && statusEffect.effect_payload_json,
    statusEffect && statusEffect.effectPayloadJson,
    template && template.effect_payload_json,
    template && template.effectPayloadJson,
    effectTemplate && effectTemplate.effect_payload_json,
    effectTemplate && effectTemplate.effectPayloadJson,
  ];
  for (var i = 0; i < candidates.length; i++) {
    if (candidates[i] && typeof candidates[i] === "object" && !Array.isArray(candidates[i])) {
      return candidates[i];
    }
  }
  return {};
}

function enrichStatusEffectSpec(spec) {
  if (!spec) return spec;
  if (typeof spec === "string") {
    var codeOnly = String(spec).trim();
    var builtinOnly = STATUS_EFFECT_BUILTIN_SPECS[codeOnly];
    if (builtinOnly) {
      var cloned = JSON.parse(JSON.stringify(builtinOnly));
      cloned.status_effect_code = codeOnly;
      cloned.statusEffectCode = codeOnly;
      return cloned;
    }
    return { code: codeOnly, status_effect_code: codeOnly, statusEffectCode: codeOnly };
  }

  var merged = {};
  var template = spec.template && typeof spec.template === "object" ? spec.template : null;
  if (!template && spec.effect && typeof spec.effect === "object") template = spec.effect;
  if (template) {
    for (var tk in template) {
      if (Object.prototype.hasOwnProperty.call(template, tk)) merged[tk] = template[tk];
    }
  }
  for (var sk in spec) {
    if (Object.prototype.hasOwnProperty.call(spec, sk)) merged[sk] = spec[sk];
  }

  var payload = resolveEffectPayload(merged);
  if (payload && Object.keys(payload).length) {
    merged.effect_payload_json = payload;
    merged.effectPayloadJson = payload;
  }

  var code = getEffectCode(merged);
  if (code && (!payload || !Object.keys(payload).length)) {
    var builtin = STATUS_EFFECT_BUILTIN_SPECS[code];
    if (builtin) {
      for (var bk in builtin) {
        if (merged[bk] === null || merged[bk] === undefined || merged[bk] === "") {
          merged[bk] = builtin[bk];
        }
      }
      payload = resolveEffectPayload(merged);
      if (payload && Object.keys(payload).length) {
        merged.effect_payload_json = payload;
        merged.effectPayloadJson = payload;
      }
    }
  }

  return merged;
}

function resolveRuntimeFields(spec) {
  spec = enrichStatusEffectSpec(spec);
  if (!spec || typeof spec !== "object") spec = {};

  if (spec.runtime && typeof spec.runtime === "object") {
    var rt = spec.runtime;
    return {
      code: String(rt.code || getEffectCode(spec)),
      kind: String(rt.kind || "buff"),
      tickPower: Math.floor(coerceNumber(rt.tickPower || rt.tick_power, 0)),
      tickIntervalSeconds: coerceNumber(rt.tickIntervalSeconds || rt.tick_interval_seconds, 0),
      damageType: String(rt.damageType || rt.damage_type || "physical"),
      isPeriodic: Boolean(rt.isPeriodic || rt.is_periodic),
    };
  }

  var payload = resolveEffectPayload(spec);
  var code = getEffectCode(spec);
  if (code && (!payload || !Object.keys(payload).length)) {
    var builtinPayload = resolveEffectPayload(STATUS_EFFECT_BUILTIN_SPECS[code] || {});
    if (builtinPayload && Object.keys(builtinPayload).length) payload = builtinPayload;
  }

  var dotSection = getStatusPayloadSection(payload, DOT_SECTION_KEYS);
  var hotSection = getStatusPayloadSection(payload, HOT_SECTION_KEYS);
  var dotAmount = amountFromSection(dotSection);
  var hotAmount = amountFromSection(hotSection);

  var kind = String(
    firstValue(spec, ["runtime_kind", "runtimeKind", "kind", "type"]) ||
      firstValue(spec, ["effect_type", "effectType"]) ||
      "buff"
  ).toLowerCase();

  if (dotAmount > 0 && !hotAmount) kind = "dot";
  else if (hotAmount > 0 && !dotAmount) kind = "hot";
  else if (payload.shield) kind = "shield";
  else if (payload.stun_seconds || payload.stunSeconds) kind = "stun";
  else if (payload.root_seconds || payload.rootSeconds) kind = "root";
  else if (payload.silence_seconds || payload.silenceSeconds) kind = "silence";
  else if (payload.slow_percent || payload.slowPercent) kind = "slow";

  var tickPower = Math.floor(coerceNumber(firstValue(spec, ["tick_power", "tickPower", "power"]), 0));
  if (kind === "dot") tickPower = Math.max(1, Math.floor(dotAmount || tickPower || 1));
  if (kind === "hot") tickPower = Math.max(1, Math.floor(hotAmount || tickPower || 1));

  var tickIntervalSeconds = coerceNumber(firstValue(spec, ["tick_interval_seconds", "tickIntervalSeconds"]), 0);
  if (tickIntervalSeconds <= 0) {
    var section = Object.keys(dotSection).length ? dotSection : hotSection;
    tickIntervalSeconds = coerceNumber(
      firstValue(section, ["tick_seconds", "tickSeconds", "tick_interval_seconds", "tickIntervalSeconds"]),
      kind === "dot" || kind === "hot" ? 1 : 0
    );
  }

  return {
    code: code,
    kind: kind,
    tickPower: kind === "dot" || kind === "hot" ? tickPower : 0,
    tickIntervalSeconds: tickIntervalSeconds,
    damageType: String(
      firstValue(Object.keys(dotSection).length ? dotSection : hotSection, ["damage_type", "damageType"]) ||
        firstValue(spec, ["damage_type", "damageType"]) ||
        (kind === "hot" ? "healing" : "physical")
    ),
    isPeriodic: kind === "dot" || kind === "hot",
  };
}

function applyStatusEffectRuntimeShape(effect) {
  effect = enrichStatusEffectSpec(effect);
  if (!effect || typeof effect !== "object") return effect;

  var existingKind = String(effect.kind || effect.type || "").toLowerCase();
  var hasKnownKind =
    existingKind === "dot" ||
    existingKind === "hot" ||
    existingKind === "stun" ||
    existingKind === "root" ||
    existingKind === "silence" ||
    existingKind === "slow" ||
    existingKind === "shield";

  // Всегда вызываем resolveRuntimeFields для заполнения tickPower и других полей
  var runtime = resolveRuntimeFields(effect);
  
  // Если есть известный kind, но нет tickPower, заполняем его из runtime
  if (hasKnownKind && !Number(effect.tickPower || effect.tick_power || 0)) {
    effect.tickPower = runtime.tickPower;
    effect.tick_power = runtime.tickPower;
    effect.tickIntervalSeconds = runtime.tickIntervalSeconds;
    effect.tick_interval_seconds = runtime.tickIntervalSeconds;
    effect.tickMs = Math.max(100, Math.floor(runtime.tickIntervalSeconds * 1000));
  } else if (!hasKnownKind) {
    // Если kind ещё не установлен, применяем все поля из runtime
    effect.kind = runtime.kind;
    effect.type = runtime.kind;
    effect.tickPower = runtime.tickPower;
    effect.tick_power = runtime.tickPower;
    effect.tickIntervalSeconds = runtime.tickIntervalSeconds;
    effect.tick_interval_seconds = runtime.tickIntervalSeconds;
    effect.tickMs = Math.max(100, Math.floor(runtime.tickIntervalSeconds * 1000) || 1000);
    effect.damageType = runtime.damageType;
    effect.damage_type = runtime.damageType;
    effect.isPeriodic = runtime.isPeriodic;
    effect.is_periodic = runtime.isPeriodic;
  }

  // Убеждаемся, что tickMs всегда установлен для периодических эффектов
  if ((effect.kind === "dot" || effect.kind === "hot") && !effect.tickMs) {
    effect.tickMs = Math.max(100, Math.floor((effect.tickIntervalSeconds || 1) * 1000));
  }

  var payload = resolveEffectPayload(effect);
  if (payload && Object.keys(payload).length) {
    effect.effect_payload_json = payload;
    effect.effectPayloadJson = payload;
  }

  return effect;
}

function isPeriodicStatusEffect(effect) {
  if (!effect || typeof effect !== "object") return false;
  var kind = String(effect.kind || effect.type || "").toLowerCase();
  if (kind === "dot" || kind === "hot") {
    return true;
  }
  // Также проверяем payload на наличие dot/hot секций, даже если kind ещё не установлен
  var payload = resolveEffectPayload(effect);
  var dotSection = getStatusPayloadSection(payload, DOT_SECTION_KEYS);
  var hotSection = getStatusPayloadSection(payload, HOT_SECTION_KEYS);
  if (Object.keys(dotSection).length || Object.keys(hotSection).length) {
    return true;
  }
  return false;
}

function statusEffectExpiresAtMs(effect) {
  if (!effect) return 0;
  var raw = effect.expires_at || effect.expiresAt;
  if (typeof raw === "string" && raw) {
    var parsed = Date.parse(raw);
    return isFinite(parsed) ? parsed : 0;
  }
  if (typeof raw === "number" && isFinite(raw) && raw > 0) return raw;
  var remainingMs = Number(effect.remaining_ms || effect.remainingMs || 0);
  if (remainingMs > 0) return Date.now() + remainingMs;
  return 0;
}

function cleanupActorEffects(actor, now) {
  if (!actor || !Array.isArray(actor.effects)) return false;
  var changed = false;
  var kept = [];
  for (var i = 0; i < actor.effects.length; i++) {
    var effect = actor.effects[i];
    var expiresAt = statusEffectExpiresAtMs(effect);
    if (expiresAt > 0 && now >= expiresAt) {
      changed = true;
      continue;
    }
    kept.push(effect);
  }
  if (changed) actor.effects = kept;
  return changed;
}

function ensureEffectTickSchedule(effect, now) {
  if (!effect.nextTickAt && effect.nextTickAt !== 0) {
    effect.nextTickAt = now;
  }
  if (!effect.tickMs) {
    var intervalSec = coerceNumber(effect.tickIntervalSeconds || effect.tick_interval_seconds, 1);
    effect.tickMs = Math.max(100, Math.floor(intervalSec * 1000) || 1000);
  }
}

/**
 * @param hooks {{
 *   applyCharacterResourceDelta: Function,
 *   broadcastJson: Function,
 *   OpCode: { MobHit: number, PlayerHit: number },
 * }}
 */
function updateStatusEffects(ctx, logger, nk, dispatcher, state, hooks) {
  if (!state || !hooks) return;

  var now = Date.now();
  var OpCode = hooks.OpCode || { MobHit: 21, PlayerHit: 22 };

  function tickActor(actor, actorType, actorId) {
    if (!actor || !Array.isArray(actor.effects) || actor.effects.length <= 0) return;

    cleanupActorEffects(actor, now);

    for (var i = 0; i < actor.effects.length; i++) {
      var effect = actor.effects[i];
      if (!isPeriodicStatusEffect(effect)) continue;

      ensureEffectTickSchedule(effect, now);

      var ticksThisFrame = 0;
      while (now >= Number(effect.nextTickAt || 0) && ticksThisFrame < 8) {
        ticksThisFrame++;
        var tickMs = Math.max(100, Number(effect.tickMs || 1000));
        effect.nextTickAt = now + tickMs;

        var amount = Math.max(
          1,
          Math.floor(
            coerceNumber(effect.tickPower || effect.tick_power || effect.power, 1) *
              coerceNumber(effect.stacks || effect.stack_count || effect.stackCount, 1) *
              coerceNumber(effect.level, 1)
          )
        );

        var kind = String(effect.kind || effect.type || "").toLowerCase();
        var damageType = String(effect.damageType || effect.damage_type || "physical");

        if (kind === "hot") {
          if (actorType === "player" && typeof hooks.applyCharacterResourceDelta === "function") {
            hooks.applyCharacterResourceDelta(
              ctx,
              nk,
              logger,
              actor,
              { hpDelta: amount },
              "hot_tick",
              { effectCode: effect.code, skillCode: effect.skillCode || effect.code }
            );
          } else if (actorType === "mob") {
            var maxHp = Math.max(1, Number(actor.maxHp || actor.max_hp || 1));
            actor.hp = Math.min(maxHp, Number(actor.hp || 0) + amount);
          }
          continue;
        }

        if (kind !== "dot") continue;

        if (actorType === "mob") {
          var beforeHp = Number(actor.hp || 0);
          if (beforeHp <= 0) continue;
          actor.hp = Math.max(0, beforeHp - amount);
          if (typeof hooks.broadcastJson === "function") {
            hooks.broadcastJson(dispatcher, OpCode.MobHit, {
              mobId: actorId,
              damage: amount,
              mobHp: actor.hp,
              mob_hp: actor.hp,
              isDot: true,
              is_dot: true,
              damageType: damageType,
              effectCode: effect.code,
            });
          }
          continue;
        }

        if (actorType === "player" && typeof hooks.applyCharacterResourceDelta === "function") {
          hooks.applyCharacterResourceDelta(
            ctx,
            nk,
            logger,
            actor,
            { hpDelta: -amount },
            "dot_tick",
            { effectCode: effect.code, skillCode: effect.skillCode || effect.code, isDot: true }
          );
          if (typeof hooks.broadcastJson === "function") {
            hooks.broadcastJson(dispatcher, OpCode.PlayerHit, {
              targetUserId: actorId,
              userId: actorId,
              damage: amount,
              hp: actor.hp,
              currentHp: actor.hp,
              isDot: true,
              is_dot: true,
              damageType: damageType,
              effectCode: effect.code,
            });
          }
        }
      }
    }
  }

  var mobs = state.mobs || {};
  for (var mobId in mobs) {
    if (!Object.prototype.hasOwnProperty.call(mobs, mobId)) continue;
    var mob = mobs[mobId];
    if (!mob || mob.state === "dead" || Number(mob.hp || 0) <= 0) continue;
    tickActor(mob, "mob", mobId);
  }

  var players = state.players || {};
  for (var userId in players) {
    if (!Object.prototype.hasOwnProperty.call(players, userId)) continue;
    var player = players[userId];
    if (!player || player.isDead || Number(player.hp || 0) <= 0) continue;
    tickActor(player, "player", userId);
  }
}

module.exports = {
  STATUS_EFFECT_BUILTIN_SPECS: STATUS_EFFECT_BUILTIN_SPECS,
  enrichStatusEffectSpec: enrichStatusEffectSpec,
  resolveRuntimeFields: resolveRuntimeFields,
  applyStatusEffectRuntimeShape: applyStatusEffectRuntimeShape,
  isPeriodicStatusEffect: isPeriodicStatusEffect,
  updateStatusEffects: updateStatusEffects,
};
