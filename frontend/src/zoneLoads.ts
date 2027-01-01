import { Relay, ZoneConfig } from "./types";

export function normalizeRelayIds(ids: number[]): number[] {
  return Array.from(new Set(ids)).sort((a, b) => a - b);
}

export function distributeLoadsEvenly(zones: ZoneConfig[], relays: Relay[]): ZoneConfig[] {
  const relayIds = [...relays].sort((a, b) => a.id - b.id).map(item => item.id);
  const enabledZones = zones.filter(item => item.enabled).sort((a, b) => a.id - b.id);
  const buckets = new Map<number, number[]>(zones.map(item => [item.id, []]));
  if (enabledZones.length && relayIds.length) {
    relayIds.forEach((relayId, index) => {
      const target = enabledZones[index % enabledZones.length];
      buckets.get(target.id)?.push(relayId);
    });
  }
  return zones.map(item => ({ ...item, relay_ids: buckets.get(item.id) ?? [] }));
}
