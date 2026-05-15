export type EffectRuntimeKind =
    | "dot"
    | "hot"
    | "buff"
    | "debuff"
    | "stun"
    | "root"
    | "silence"
    | "slow"
    | "shield";

export type EffectRuntime = {
    code: string;
    kind: EffectRuntimeKind;
    tickPower: number;
    tickIntervalSeconds: number;
    damageType: string;
    isPeriodic: boolean;
    guaranteedProc: boolean;
    procChancePercent: number;
};

export type StatusEffectSpec = Record<string, unknown> & {
    code?: string;
    runtime?: EffectRuntime;
    runtimeKind?: EffectRuntimeKind;
    runtime_kind?: EffectRuntimeKind;
};

const DOT_SECTION_KEYS = [
    "dot",
    "damage_over_time",
    "damageOverTime",
    "bleed",
    "burn",
    "poison",
] as const;

const HOT_SECTION_KEYS = [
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
] as const;

const BUILTIN_EFFECTS: Record<string, StatusEffectSpec> = {
    bleeding: {
        code: "bleeding",
        title: "Кровотечение",
        effect_type: "debuff",
        target_type: "enemy",
        tick_interval_seconds: 1,
        max_stacks: 5,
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
        target_type: "enemy",
        tick_interval_seconds: 1,
        max_stacks: 5,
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
        target_type: "enemy",
        tick_interval_seconds: 1.5,
        max_stacks: 4,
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

function coerceNumber(value: unknown, fallback = 0): number {
    if (value == null || value === "") return fallback;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
}

function firstValue(source: Record<string, unknown> | null | undefined, keys: string[]): unknown {
    if (!source) return undefined;
    for (const key of keys) {
        const value = source[key];
        if (value != null && value !== "") return value;
    }
    return undefined;
}

function extractSection(payload: Record<string, unknown> | null, keys: readonly string[]): Record<string, unknown> {
    if (!payload) return {};
    for (const key of keys) {
        const section = payload[key];
        if (section && typeof section === "object" && !Array.isArray(section)) {
            return section as Record<string, unknown>;
        }
        if (section != null && section !== "") {
            return { power: section, code: key };
        }
    }
    return {};
}

function amountFromSection(section: Record<string, unknown>): number {
    for (const key of ["power", "amount", "value", "damage", "hp", "healing", "per_tick", "perTick"]) {
        const amount = coerceNumber(section[key], 0);
        if (amount > 0) return amount;
    }
    return 0;
}

export function resolveEffectPayload(spec: StatusEffectSpec | null | undefined): Record<string, unknown> {
    if (!spec) return {};

    const nestedPayload = spec.payload && typeof spec.payload === "object"
        ? spec.payload as Record<string, unknown>
        : {};
    const statusEffect = nestedPayload.statusEffect && typeof nestedPayload.statusEffect === "object"
        ? nestedPayload.statusEffect as Record<string, unknown>
        : null;
    const template = spec.template && typeof spec.template === "object"
        ? spec.template as Record<string, unknown>
        : null;
    const effectTemplate = spec.effect && typeof spec.effect === "object"
        ? spec.effect as Record<string, unknown>
        : null;

    const candidates = [
        spec.effect_payload_json,
        spec.effectPayloadJson,
        spec.effectPayload,
        statusEffect?.effect_payload_json,
        statusEffect?.effectPayloadJson,
        template?.effect_payload_json,
        template?.effectPayloadJson,
        effectTemplate?.effect_payload_json,
        effectTemplate?.effectPayloadJson,
    ];

    for (const candidate of candidates) {
        if (candidate && typeof candidate === "object" && !Array.isArray(candidate)) {
            return candidate as Record<string, unknown>;
        }
    }

    return {};
}

export function getEffectCode(spec: StatusEffectSpec | string | null | undefined): string {
    if (!spec) return "";
    if (typeof spec === "string") return spec.trim();

    const direct = String(
        firstValue(spec, ["status_effect_code", "statusEffectCode", "effect_code", "effectCode", "code"]) ?? "",
    ).trim();
    if (direct) return direct;

    for (const nestedKey of ["template", "effect"] as const) {
        const nested = spec[nestedKey];
        if (nested && typeof nested === "object") {
            const nestedCode = String(
                firstValue(nested as Record<string, unknown>, [
                    "status_effect_code",
                    "statusEffectCode",
                    "effect_code",
                    "effectCode",
                    "code",
                ]) ?? "",
            ).trim();
            if (nestedCode) return nestedCode;
        }
    }

    return "";
}

export function getBuiltinEffect(code: string): StatusEffectSpec | null {
    const builtin = BUILTIN_EFFECTS[code];
    return builtin ? structuredClone(builtin) : null;
}

export function resolveProcChancePercent(spec: StatusEffectSpec | null | undefined): number {
    const raw = firstValue(spec ?? {}, [
        "proc_chance_percent",
        "procChancePercent",
        "chance_percent",
        "chancePercent",
        "application_chance_percent",
        "applicationChancePercent",
    ]);

    if (raw == null) return 100;
    const chance = Math.floor(coerceNumber(raw, 100));
    if (chance <= 0) return 100;
    return Math.max(1, Math.min(100, chance));
}

export function resolveRuntimeFields(spec: StatusEffectSpec | null | undefined): EffectRuntime {
    const base = spec && typeof spec === "object" ? spec : {};
    if (base.runtime && typeof base.runtime === "object") {
        const runtime = base.runtime as EffectRuntime;
        return {
            code: String(runtime.code || getEffectCode(base)),
            kind: runtime.kind || "buff",
            tickPower: Number(runtime.tickPower || 0),
            tickIntervalSeconds: Number(runtime.tickIntervalSeconds || 0),
            damageType: String(runtime.damageType || "physical"),
            isPeriodic: Boolean(runtime.isPeriodic),
            guaranteedProc: Boolean(runtime.guaranteedProc),
            procChancePercent: Number(runtime.procChancePercent || 100),
        };
    }

    const payload = resolveEffectPayload(base);
    const dotSection = extractSection(payload, DOT_SECTION_KEYS);
    const hotSection = extractSection(payload, HOT_SECTION_KEYS);
    const dotAmount = amountFromSection(dotSection);
    const hotAmount = amountFromSection(hotSection);

    let kind = String(
        firstValue(base, ["runtime_kind", "runtimeKind", "kind", "type"])
        ?? firstValue(base, ["effect_type", "effectType"])
        ?? "buff",
    ).toLowerCase() as EffectRuntimeKind;

    if (dotAmount > 0 && !hotAmount) kind = "dot";
    else if (hotAmount > 0 && !dotAmount) kind = "hot";
    else if (payload.shield) kind = "shield";
    else if (payload.stun_seconds || payload.stunSeconds) kind = "stun";
    else if (payload.root_seconds || payload.rootSeconds) kind = "root";
    else if (payload.silence_seconds || payload.silenceSeconds) kind = "silence";
    else if (payload.slow_percent || payload.slowPercent) kind = "slow";

    let tickPower = Math.floor(coerceNumber(firstValue(base, ["tick_power", "tickPower", "power"]), 0));
    if (kind === "dot") tickPower = Math.max(1, Math.floor(dotAmount || tickPower || 1));
    if (kind === "hot") tickPower = Math.max(1, Math.floor(hotAmount || tickPower || 1));

    let tickIntervalSeconds = coerceNumber(
        firstValue(base, ["tick_interval_seconds", "tickIntervalSeconds"]),
        0,
    );
    if (tickIntervalSeconds <= 0) {
        tickIntervalSeconds = coerceNumber(
            firstValue(dotSection.length ? dotSection : hotSection, ["tick_seconds", "tickSeconds", "tick_interval_seconds", "tickIntervalSeconds"]),
            kind === "dot" || kind === "hot" ? 1 : 0,
        );
    }

    const procChancePercent = resolveProcChancePercent(base);

    return {
        code: getEffectCode(base),
        kind,
        tickPower: kind === "dot" || kind === "hot" ? tickPower : 0,
        tickIntervalSeconds,
        damageType: String(
            firstValue(dotSection.length ? dotSection : hotSection, ["damage_type", "damageType"])
            ?? firstValue(base, ["damage_type", "damageType"])
            ?? (kind === "hot" ? "healing" : "physical"),
        ),
        isPeriodic: kind === "dot" || kind === "hot",
        guaranteedProc: procChancePercent >= 100,
        procChancePercent,
    };
}

export function enrichStatusEffectSpec(spec: StatusEffectSpec | string | null | undefined): StatusEffectSpec {
    if (spec == null) return {};
    if (typeof spec === "string") {
        const code = spec.trim();
        return getBuiltinEffect(code) ?? {
            code,
            status_effect_code: code,
            statusEffectCode: code,
        };
    }

    const template = spec.template && typeof spec.template === "object"
        ? spec.template as Record<string, unknown>
        : spec.effect && typeof spec.effect === "object"
            ? spec.effect as Record<string, unknown>
            : null;

    const merged: StatusEffectSpec = {};
    if (template) Object.assign(merged, template);
    Object.assign(merged, spec);

    const payload = resolveEffectPayload(merged);
    if (Object.keys(payload).length) {
        merged.effect_payload_json = payload;
        merged.effectPayloadJson = payload;
    }

    const code = getEffectCode(merged);
    if (code && !Object.keys(resolveEffectPayload(merged)).length) {
        const builtin = getBuiltinEffect(code);
        if (builtin) {
            for (const [key, value] of Object.entries(builtin)) {
                if (merged[key] == null || merged[key] === "") {
                    merged[key] = value;
                }
            }
        }
    }

    const runtime = resolveRuntimeFields(merged);
    merged.runtime = runtime;
    merged.runtimeKind = runtime.kind;
    merged.runtime_kind = runtime.kind;
    merged.tickPower = runtime.tickPower;
    merged.tick_power = runtime.tickPower;
    merged.tickIntervalSeconds = runtime.tickIntervalSeconds;
    merged.tick_interval_seconds = runtime.tickIntervalSeconds;
    merged.guaranteedProc = runtime.guaranteedProc;
    merged.guaranteed_proc = runtime.guaranteedProc;
    merged.procChancePercent = runtime.procChancePercent;
    merged.proc_chance_percent = runtime.procChancePercent;

    if (runtime.isPeriodic) {
        merged.kind = runtime.kind;
        merged.type = runtime.kind;
    }

    return merged;
}

function specPayloadScore(spec: StatusEffectSpec): number {
    const enriched = enrichStatusEffectSpec(spec);
    const payload = resolveEffectPayload(enriched);
    const runtime = resolveRuntimeFields(enriched);
    let score = Object.keys(payload).length * 2;
    if (runtime.isPeriodic) score += 40;
    if (runtime.tickPower > 0) score += 20 + runtime.tickPower;
    if (enriched.title) score += 2;
    if (spec.effect_payload_json && typeof spec.effect_payload_json === "object") score += 15;
    if (spec.effectPayloadJson && typeof spec.effectPayloadJson === "object") score += 15;
    return score;
}

export function mergeStatusEffectSpecs(...lists: unknown[]): StatusEffectSpec[] {
    const mergedByCode = new Map<string, StatusEffectSpec>();
    const order: string[] = [];

    for (const rawList of lists) {
        const list = Array.isArray(rawList) ? rawList : rawList ? [rawList] : [];
        for (const item of list) {
            if (!item) continue;
            const spec = enrichStatusEffectSpec(
                typeof item === "object" ? item as StatusEffectSpec : String(item),
            );
            const code = getEffectCode(spec);
            const key = code || `__anonymous_${order.length}`;
            const existing = mergedByCode.get(key);
            if (!existing) {
                mergedByCode.set(key, spec);
                order.push(key);
                continue;
            }
            if (specPayloadScore(spec) >= specPayloadScore(existing)) {
                mergedByCode.set(key, spec);
            }
        }
    }

    return order
        .map((key) => mergedByCode.get(key))
        .filter((spec): spec is StatusEffectSpec => Boolean(spec));
}

export function shouldApplyProc(spec: StatusEffectSpec | null | undefined, rollPercent: (chance: number) => boolean): boolean {
    const chance = resolveProcChancePercent(spec ?? undefined);
    if (chance >= 100) return true;
    return rollPercent(chance);
}
