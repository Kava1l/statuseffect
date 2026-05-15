import {
    enrichStatusEffectSpec,
    mergeStatusEffectSpecs,
    resolveRuntimeFields,
    type EffectRuntimeKind,
    type StatusEffectSpec,
} from "./effectSchema";

export type RuntimeStatusEffect = {
    code: string;
    title: string;
    kind: EffectRuntimeKind | string;
    effect_type: string;
    effectType: string;
    control: string;
    stacks: number;
    level: number;
    tickPower: number;
    tickIntervalSeconds: number;
    guaranteedProc: boolean;
    procChancePercent: number;
    expiresAt: number;
    damageType: string;
};

export function normalizeRuntimeStatusEffects(raw: unknown): RuntimeStatusEffect[] {
    if (!Array.isArray(raw)) {
        return [];
    }

    const result: RuntimeStatusEffect[] = [];

    for (const item of raw) {
        if (!item || typeof item !== "object") {
            continue;
        }

        const spec = enrichStatusEffectSpec(item as StatusEffectSpec);
        const code = String(spec.code ?? "").trim();
        if (!code) continue;

        const runtime = resolveRuntimeFields(spec);
        const effectType = runtime.kind === "dot"
            ? "debuff"
            : runtime.kind === "hot"
                ? "buff"
                : String(spec.effect_type ?? spec.effectType ?? runtime.kind);

        result.push({
            code,
            title: String(spec.title ?? code),
            kind: runtime.kind,
            effect_type: effectType,
            effectType,
            control: String(spec.control ?? ""),
            stacks: Math.max(1, Number(spec.stacks ?? spec.stack_count ?? spec.stackCount ?? 1)),
            level: Math.max(1, Number(spec.level ?? 1)),
            tickPower: runtime.tickPower,
            tickIntervalSeconds: runtime.tickIntervalSeconds,
            guaranteedProc: runtime.guaranteedProc,
            procChancePercent: runtime.procChancePercent,
            expiresAt: Number(spec.expiresAt ?? spec.expires_at ?? 0),
            damageType: runtime.damageType,
        });
    }

    return result;
}

export function getAppliedStatusEffectsFromPayload(
    payload: Record<string, unknown>,
): RuntimeStatusEffect[] {
    const candidates = [
        payload.appliedStatusEffects,
        payload.applied_status_effects,
        payload.effects,
    ];

    for (const candidate of candidates) {
        const normalized = normalizeRuntimeStatusEffects(candidate);
        if (normalized.length) {
            return normalized;
        }
    }

    return [];
}

export {
    enrichStatusEffectSpec,
    mergeStatusEffectSpecs,
    resolveRuntimeFields,
};
