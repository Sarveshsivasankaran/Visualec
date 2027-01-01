import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { Check, LayoutGrid, MousePointer2, Pencil, Plus, RefreshCw, RotateCcw, Save, Trash2, X } from "lucide-react";
import { apiBase, errorMessage, request } from "../api";
import { Relay, ZoneConfig } from "../types";
import { distributeLoadsEvenly, normalizeRelayIds } from "../zoneLoads";

const palette = ["#6ee7a8", "#5ec8d8", "#f2c166", "#a8e6cf", "#f08080"];
const handles = ["n", "ne", "e", "se", "s", "sw", "w", "nw"] as const;
const candidatePins = [4, 5, 6, 7, 15, 16, 17, 18, 21, 8, 9, 10, 11, 12, 13, 14];
const applianceTypes = ["prototype", "lighting", "fan", "hvac", "plug"] as const;
const minimumZoneSize = 0.04;
const maxEspRelays = 4;

type ResizeHandle = (typeof handles)[number];
type Interaction = ResizeHandle | "move";
type Point = { x: number; y: number };
type Bounds = { left: number; top: number; right: number; bottom: number };
type DragState = {
  id: number;
  interaction: Interaction;
  pointerId: number;
  startX: number;
  startY: number;
  coordinates: Point[];
  bounds: Bounds;
};
type LoadForm = {
  name: string;
  gpio_pin: number;
  rated_wattage: number;
  appliance_type: string;
  active_low: boolean;
  assignToSelected: boolean;
};

function clamp(value: number, minimum: number, maximum: number) {
  return Math.max(minimum, Math.min(maximum, value));
}

function getBounds(coordinates: Point[]): Bounds {
  const xs = coordinates.map(point => point.x);
  const ys = coordinates.map(point => point.y);
  return {
    left: Math.min(...xs),
    top: Math.min(...ys),
    right: Math.max(...xs),
    bottom: Math.max(...ys),
  };
}

function moveCoordinates(coordinates: Point[], bounds: Bounds, dx: number, dy: number) {
  const width = bounds.right - bounds.left;
  const height = bounds.bottom - bounds.top;
  const left = clamp(bounds.left + dx, 0, 1 - width);
  const top = clamp(bounds.top + dy, 0, 1 - height);
  const offsetX = left - bounds.left;
  const offsetY = top - bounds.top;
  return coordinates.map(point => ({ x: point.x + offsetX, y: point.y + offsetY }));
}

function resizeCoordinates(coordinates: Point[], bounds: Bounds, handle: ResizeHandle, dx: number, dy: number) {
  let { left, top, right, bottom } = bounds;
  if (handle.includes("w")) left = clamp(left + dx, 0, right - minimumZoneSize);
  if (handle.includes("e")) right = clamp(right + dx, left + minimumZoneSize, 1);
  if (handle.includes("n")) top = clamp(top + dy, 0, bottom - minimumZoneSize);
  if (handle.includes("s")) bottom = clamp(bottom + dy, top + minimumZoneSize, 1);

  const oldWidth = Math.max(bounds.right - bounds.left, Number.EPSILON);
  const oldHeight = Math.max(bounds.bottom - bounds.top, Number.EPSILON);
  const width = right - left;
  const height = bottom - top;
  return coordinates.map(point => ({
    x: left + ((point.x - bounds.left) / oldWidth) * width,
    y: top + ((point.y - bounds.top) / oldHeight) * height,
  }));
}

function nextFreePin(existing: Relay[]): number {
  const used = new Set(existing.map(item => item.gpio_pin).filter((pin): pin is number => typeof pin === "number"));
  return candidatePins.find(pin => !used.has(pin)) ?? 7;
}

export default function ZoneEditor({ cameraConnected, relays }: { cameraConnected: boolean; relays: Relay[] }) {
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loadingZones, setLoadingZones] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [reloadTick, setReloadTick] = useState(0);
  const [zones, setZones] = useState<ZoneConfig[]>([]);
  const [savedSnapshot, setSavedSnapshot] = useState("[]");
  const [mountedRelays, setMountedRelays] = useState<Relay[] | null>(null);
  const [relayOverride, setRelayOverride] = useState<{ items: Relay[]; key: string } | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [editingLoadId, setEditingLoadId] = useState<number | null>(null);
  const [creatingLoad, setCreatingLoad] = useState(false);
  const [loadForm, setLoadForm] = useState<LoadForm>({
    name: "",
    gpio_pin: 7,
    rated_wattage: 9,
    appliance_type: "prototype",
    active_low: true,
    assignToSelected: true,
  });
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const drag = useRef<DragState | null>(null);
  const zoneLoad = useRef<AbortController | null>(null);

  const relaysKey = useMemo(
    () => relays.map(r => `${r.id}:${r.name}:${r.rated_wattage}:${r.gpio_pin ?? ""}:${r.appliance_type ?? ""}:${r.active_low ?? ""}`).join("|"),
    [relays],
  );

  const localRelays = useMemo(
    () =>
      relayOverride && relayOverride.key === relaysKey
        ? relayOverride.items
        : relays.length
          ? relays
          : mountedRelays ?? [],
    [relayOverride, relaysKey, relays, mountedRelays],
  );

  const applyServerZones = useCallback((value: ZoneConfig[]) => {
    // A workspace GET started before a mutation can contain stale data.
    zoneLoad.current?.abort();
    setZones(value);
    setSavedSnapshot(JSON.stringify(value));
    setLoadError("");
    setLoadingZones(false);
  }, []);

  const retryWorkspace = useCallback(() => {
    setLoadingZones(true);
    setLoadError("");
    setReloadTick(tick => tick + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    zoneLoad.current = controller;
    request<ZoneConfig[]>("/api/zones", { signal: controller.signal })
      .then(value => {
        if (controller.signal.aborted) return;
        applyServerZones(value);
        setSelected(prev => (value.some(z => z.id === prev) ? prev : value[0]?.id ?? null));
      })
      .catch(err => {
        if (controller.signal.aborted) return;
        setLoadError(errorMessage(err));
        setLoadingZones(false);
      });
    request<Relay[]>("/api/relays")
      .then(value => {
        if (!cancelled && value.length) setMountedRelays(value);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [applyServerZones, reloadTick]);

  const active = useMemo(() => zones.find(zone => zone.id === selected) ?? null, [zones, selected]);
  const relayMap = useMemo(() => new Map(localRelays.map(item => [item.id, item])), [localRelays]);
  const editedLoad = editingLoadId === null ? undefined : relayMap.get(editingLoadId);
  const dirty = useMemo(() => JSON.stringify(zones) !== savedSnapshot, [zones, savedSnapshot]);
  const loadFormError = useMemo(() => {
    if (!creatingLoad && editingLoadId === null) return "";
    if (!loadForm.name.trim()) return "Enter a load name.";
    if (!Number.isFinite(loadForm.gpio_pin) || loadForm.gpio_pin < 0 || loadForm.gpio_pin > 48) {
      return "GPIO pin must be between 0 and 48.";
    }
    if (!Number.isFinite(loadForm.rated_wattage) || loadForm.rated_wattage < 0 || loadForm.rated_wattage > 10000) {
      return "Wattage must be between 0 and 10,000 W.";
    }
    return "";
  }, [creatingLoad, editingLoadId, loadForm]);

  function discardChanges() {
    const restored = JSON.parse(savedSnapshot) as ZoneConfig[];
    setZones(restored);
    setSelected(prev => (restored.some(z => z.id === prev) ? prev : restored[0]?.id ?? null));
    setNotice("Discarded unsaved changes.");
  }

  function zoneWatts(zone: ZoneConfig): number {
    return zone.relay_ids.reduce((sum, id) => sum + (relayMap.get(id)?.rated_wattage ?? 0), 0);
  }

  function startInteraction(event: PointerEvent<HTMLElement>, id: number, interaction: Interaction) {
    const zone = zones.find(item => item.id === id);
    if (!zone || !canvasRef.current) return;
    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.setPointerCapture(event.pointerId);
    const coordinates = zone.coordinates.map(point => ({ ...point }));
    drag.current = {
      id,
      interaction,
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      coordinates,
      bounds: getBounds(coordinates),
    };
    setSelected(id);
  }

  function continueInteraction(event: PointerEvent<HTMLElement>) {
    const current = drag.current;
    const canvas = canvasRef.current;
    if (!current || !canvas || current.pointerId !== event.pointerId) return;
    const dx = (event.clientX - current.startX) / canvas.clientWidth;
    const dy = (event.clientY - current.startY) / canvas.clientHeight;
    const coordinates =
      current.interaction === "move"
        ? moveCoordinates(current.coordinates, current.bounds, dx, dy)
        : resizeCoordinates(current.coordinates, current.bounds, current.interaction, dx, dy);
    setZones(value => value.map(zone => (zone.id === current.id ? { ...zone, coordinates } : zone)));
  }

  function endInteraction(event: PointerEvent<HTMLElement>) {
    if (drag.current?.pointerId !== event.pointerId) return;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    drag.current = null;
  }

  function moveWithKeyboard(event: KeyboardEvent<HTMLElement>, zone: ZoneConfig) {
    const step = event.shiftKey ? 0.025 : 0.01;
    const movement: Record<string, Point> = {
      ArrowLeft: { x: -step, y: 0 },
      ArrowRight: { x: step, y: 0 },
      ArrowUp: { x: 0, y: -step },
      ArrowDown: { x: 0, y: step },
    };
    const delta = movement[event.key];
    if (!delta) return;
    event.preventDefault();
    setSelected(zone.id);
    setZones(value =>
      value.map(item =>
        item.id === zone.id
          ? { ...item, coordinates: moveCoordinates(item.coordinates, getBounds(item.coordinates), delta.x, delta.y) }
          : item,
      ),
    );
  }

  async function run(action: () => Promise<void>) {
    if (saving) return;
    setError("");
    setNotice("");
    setSaving(true);
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function save() {
    const saved = await request<ZoneConfig[]>("/api/zones", { method: "PUT", body: JSON.stringify(zones) });
    applyServerZones(saved);
    setNotice("Layout and load assignments saved.");
  }

  async function distribute() {
    const next = distributeLoadsEvenly(zones, localRelays);
    const saved = await request<ZoneConfig[]>("/api/zones", { method: "PUT", body: JSON.stringify(next) });
    applyServerZones(saved);
    setNotice("Distributed loads evenly across enabled zones.");
  }

  async function reset() {
    if (!confirm("Restore the three default zones? Custom zones will be removed.")) return;
    const defaults = await request<ZoneConfig[]>("/api/zones/reset-default", { method: "POST" });
    applyServerZones(defaults);
    setSelected(defaults[0]?.id ?? null);
    setNotice("Restored default zone layout.");
  }

  async function add() {
    const next = Math.max(0, ...zones.map(zone => zone.id)) + 1;
    const zone: ZoneConfig = {
      id: next,
      name: `Zone ${next}`,
      colour: palette[zones.length % palette.length],
      enabled: true,
      zone_type: "rectangle",
      coordinates: [
        { x: 0.35, y: 0.3 },
        { x: 0.65, y: 0.3 },
        { x: 0.65, y: 0.75 },
        { x: 0.35, y: 0.75 },
      ],
      relay_ids: [],
      auto_control_enabled: true,
    };
    const saved = await request<{ id: number }>("/api/zones", {
      method: "POST",
      body: JSON.stringify({ ...zone, id: undefined }),
    });
    const refreshed = await request<ZoneConfig[]>("/api/zones");
    applyServerZones(refreshed);
    setSelected(saved.id);
    setNotice(`Created ${zone.name}. Assign one or more loads below.`);
  }

  async function remove() {
    if (!active || !confirm(`Delete ${active.name}?`)) return;
    await request(`/api/zones/${active.id}`, { method: "DELETE" });
    const refreshed = await request<ZoneConfig[]>("/api/zones");
    applyServerZones(refreshed);
    setSelected(refreshed[0]?.id ?? null);
    setNotice(`Deleted ${active.name}.`);
  }

  function patch(values: Partial<ZoneConfig>) {
    setNotice("");
    setZones(value => value.map(zone => (zone.id === selected ? { ...zone, ...values } : zone)));
  }

  function openNewLoadForm() {
    const nextSlot = [1, 2, 3, 4].find(slot => !localRelays.some(item => item.id === slot)) ?? localRelays.length + 1;
    setEditingLoadId(null);
    setCreatingLoad(true);
    setLoadForm({
      name: active ? `${active.name} load ${nextSlot}` : `Load ${nextSlot}`,
      gpio_pin: nextFreePin(localRelays),
      rated_wattage: 9,
      appliance_type: "prototype",
      active_low: true,
      assignToSelected: Boolean(active),
    });
  }

  function openEditLoadForm(relay: Relay) {
    setCreatingLoad(false);
    setEditingLoadId(relay.id);
    setLoadForm({
      name: relay.name,
      gpio_pin: relay.gpio_pin ?? nextFreePin(localRelays.filter(item => item.id !== relay.id)),
      rated_wattage: relay.rated_wattage,
      appliance_type: relay.appliance_type ?? "prototype",
      active_low: relay.active_low ?? true,
      assignToSelected: false,
    });
  }

  function closeLoadForm() {
    setCreatingLoad(false);
    setEditingLoadId(null);
  }

  async function submitLoadForm() {
    const payload = {
      name: loadForm.name.trim(),
      gpio_pin: Number(loadForm.gpio_pin),
      rated_wattage: Number(loadForm.rated_wattage),
      appliance_type: loadForm.appliance_type,
      active_low: loadForm.active_low,
    };
    if (creatingLoad) {
      const created = await request<Relay>("/api/relays", { method: "POST", body: JSON.stringify(payload) });
      const refreshedRelays = await request<Relay[]>("/api/relays");
      setRelayOverride({ items: refreshedRelays, key: relaysKey });
      if (loadForm.assignToSelected && active) {
        const nextIds = normalizeRelayIds([...active.relay_ids, created.id]);
        const nextZones = zones.map(zone => (zone.id === active.id ? { ...zone, relay_ids: nextIds } : zone));
        const savedZones = await request<ZoneConfig[]>("/api/zones", { method: "PUT", body: JSON.stringify(nextZones) });
        applyServerZones(savedZones);
        setNotice(`Created "${created.name}" and assigned it to ${active.name}.`);
      } else {
        setNotice(`Created load "${created.name}".`);
      }
    } else if (editingLoadId !== null) {
      const updated = await request<Relay>(`/api/relays/${editingLoadId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      const refreshedRelays = await request<Relay[]>("/api/relays");
      setRelayOverride({ items: refreshedRelays, key: relaysKey });
      setNotice(`Updated load "${updated.name}".`);
    }
    closeLoadForm();
  }

  async function removeLoad(relay: Relay) {
    if (!confirm(`Delete load "${relay.name}"? It will be turned off and unassigned from all zones.`)) return;
    await request(`/api/relays/${relay.id}`, { method: "DELETE" });
    const [refreshedRelays, refreshedZones] = await Promise.all([
      request<Relay[]>("/api/relays"),
      request<ZoneConfig[]>("/api/zones"),
    ]);
    setRelayOverride({ items: refreshedRelays, key: relaysKey });
    applyServerZones(refreshedZones);
    if (editingLoadId === relay.id) closeLoadForm();
    setNotice(`Removed load "${relay.name}".`);
  }

  return (
    <div className="page">
      <header className="topbar">
        <div className="topbar-title-group">
          <p className="eyebrow">Spatial intelligence</p>
          <h1>Zone studio</h1>
        </div>
        <div className="top-actions">
          <button
            type="button"
            className="button ghost"
            disabled={saving || !zones.length || !localRelays.length}
            onClick={() => run(distribute)}
          >
            <LayoutGrid size={15} />
            Distribute evenly
          </button>
          <button type="button" className="button dark" disabled={saving} onClick={() => run(reset)}>
            <RotateCcw size={15} />
            Reset
          </button>
          {dirty ? (
            <button type="button" className="button ghost" disabled={saving} onClick={discardChanges}>
              Discard
            </button>
          ) : null}
          <button
            type="button"
            className={`button primary ${dirty ? "dirty" : ""}`}
            aria-busy={saving}
            disabled={saving || !zones.length}
            onClick={() => run(save)}
          >
            <Save size={15} />
            {saving ? "Saving…" : dirty ? "Save layout *" : "Save layout"}
          </button>
        </div>
      </header>

      {loadError ? (
        <div className="status-banner danger status-banner-row" role="alert">
          <p>{loadError}</p>
          <button type="button" className="tiny-button" onClick={retryWorkspace} disabled={saving}>
            <RefreshCw size={12} />
            Retry
          </button>
        </div>
      ) : null}
      {error && <p className="status-banner danger" role="alert">{error}</p>}
      {notice && <p className="status-banner good" role="status">{notice}</p>}

      <div className="editor-layout">
        <section className="editor-canvas panel">
          <div className="panel-heading">
            <div className="panel-heading-left">
              <MousePointer2 size={17} />
              <div className="panel-heading-text">
                <strong>Move and resize zones</strong>
                <small>Drag inside to move · drag borders or corners to resize</small>
              </div>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={() => run(add)}
              disabled={saving || zones.length >= 8}
              aria-label="Add zone"
              title="Add zone"
            >
              <Plus size={18} />
            </button>
          </div>
          <div className="canvas-feed" ref={canvasRef}>
            {cameraConnected ? (
              <img src={`${apiBase}/api/camera/stream`} alt="Camera preview for zone editing" draggable={false} />
            ) : (
              <div className="hardware-offline">
                <strong>Physical camera required</strong>
                <span>Zone shapes resume when the live camera reconnects. You can still assign loads in the inspector.</span>
              </div>
            )}
            {cameraConnected
              ? zones.map(zone => {
                  const bounds = getBounds(zone.coordinates);
                  const isSelected = selected === zone.id;
                  const loadCount = zone.relay_ids.length;
                  return (
                    <div
                      key={zone.id}
                      role="button"
                      tabIndex={0}
                      aria-label={`Move ${zone.name}. Use arrow keys for precise positioning.`}
                      aria-pressed={isSelected}
                      className={`zone-shape ${isSelected ? "selected" : ""}`}
                      onPointerDown={event => startInteraction(event, zone.id, "move")}
                      onPointerMove={continueInteraction}
                      onPointerUp={endInteraction}
                      onPointerCancel={endInteraction}
                      onKeyDown={event => moveWithKeyboard(event, zone)}
                      style={{
                        left: `${bounds.left * 100}%`,
                        top: `${bounds.top * 100}%`,
                        width: `${(bounds.right - bounds.left) * 100}%`,
                        height: `${(bounds.bottom - bounds.top) * 100}%`,
                        borderColor: zone.colour,
                        background: `${zone.colour}22`,
                      }}
                    >
                      <span className="zone-shape-label" style={{ background: zone.colour }}>
                        {zone.name}
                      </span>
                      <small className="zone-shape-loads">
                        {loadCount ? `${loadCount} ${loadCount === 1 ? "load" : "loads"} · ${zoneWatts(zone)}W` : "No loads"}
                      </small>
                      {handles.map(handle => (
                        <button
                          key={handle}
                          type="button"
                          className="zone-resize-handle"
                          data-handle={handle}
                          aria-label={`Resize ${zone.name} from ${handle} border`}
                          style={{ color: zone.colour }}
                          onPointerDown={event => startInteraction(event, zone.id, handle)}
                          onPointerMove={continueInteraction}
                          onPointerUp={endInteraction}
                          onPointerCancel={endInteraction}
                        />
                      ))}
                    </div>
                  );
                })
              : null}
          </div>
        </section>

        <aside className="inspector panel">
          <div className="panel-heading">
            <div className="panel-heading-text">
              <strong>Zone inspector</strong>
              <small>
                {active
                  ? `Editing ${active.name}${dirty ? " · Unsaved changes" : ""}`
                  : loadingZones
                    ? "Loading zones…"
                    : loadError
                      ? "Zones unavailable"
                      : "Select a zone"}
              </small>
            </div>
          </div>

          {zones.length ? (
            <div className="zone-tabs" role="tablist" aria-label="Select zone">
              {zones.map(zone => (
                <button
                  key={zone.id}
                  type="button"
                  role="tab"
                  aria-selected={selected === zone.id}
                  className={`zone-tab ${selected === zone.id ? "active" : ""}`}
                  onClick={() => setSelected(zone.id)}
                >
                  <i className="circuit-dot" style={{ background: zone.colour }} />
                  <span>{zone.name}</span>
                  <small>{zone.relay_ids.length}</small>
                </button>
              ))}
            </div>
          ) : null}

          {active ? (
            <div className="form-stack">
              <label>
                Name
                <input value={active.name} onChange={event => patch({ name: event.target.value })} />
              </label>
              <label>
                Geometry
                <select
                  value={active.zone_type}
                  onChange={event => patch({ zone_type: event.target.value as ZoneConfig["zone_type"] })}
                >
                  <option value="rectangle">Rectangle</option>
                  <option value="polygon">Polygon</option>
                </select>
              </label>
              <fieldset>
                <legend>Accent colour</legend>
                <div className="palette">
                  {palette.map(colour => (
                    <button
                      key={colour}
                      type="button"
                      aria-label={`Use ${colour}`}
                      onClick={() => patch({ colour })}
                      style={{ background: colour }}
                    >
                      {active.colour === colour && <Check size={14} />}
                    </button>
                  ))}
                </div>
              </fieldset>

              <fieldset className="load-fieldset">
                <div className="fieldset-head">
                  <legend>Assigned loads</legend>
                  <div className="fieldset-actions">
                    <span className="load-summary-badge">
                      {active.relay_ids.length} / {localRelays.length} · {zoneWatts(active)}W
                    </span>
                    {localRelays.length > 0 && (
                      <button
                        type="button"
                        className="tiny-button"
                        onClick={() => patch({ relay_ids: normalizeRelayIds(localRelays.map(r => r.id)) })}
                      >
                        All
                      </button>
                    )}
                    {active.relay_ids.length > 0 && (
                      <button type="button" className="tiny-button" onClick={() => patch({ relay_ids: [] })}>
                        Clear
                      </button>
                    )}
                  </div>
                </div>
                <p className="field-help">Check multiple loads to assign more than one circuit to this zone.</p>
                <div className="load-checklist">
                  {localRelays.length ? (
                    localRelays.map(relay => {
                      const otherZones = zones
                        .filter(z => z.id !== active.id && z.relay_ids.includes(relay.id))
                        .map(z => z.name);
                      return (
                        <div className="load-option" key={relay.id}>
                          <label className="toggle-row">
                            <span>
                              <strong>{relay.name}</strong>
                              <small>
                                {relay.rated_wattage}W · GPIO {relay.gpio_pin ?? "—"} · {relay.appliance_type ?? "prototype"}
                                {otherZones.length ? ` · Also in ${otherZones.join(", ")}` : ""}
                              </small>
                            </span>
                            <input
                              type="checkbox"
                              aria-label={`Assign ${relay.name} to ${active.name}`}
                              checked={active.relay_ids.includes(relay.id)}
                              onChange={event =>
                                patch({
                                  relay_ids: event.target.checked
                                    ? normalizeRelayIds([...active.relay_ids, relay.id])
                                    : active.relay_ids.filter(id => id !== relay.id),
                                })
                              }
                            />
                          </label>
                          <button
                            type="button"
                            className="tiny-icon-button"
                            aria-label={`Edit ${relay.name}`}
                            onClick={() => openEditLoadForm(relay)}
                          >
                            <Pencil size={13} />
                          </button>
                        </div>
                      );
                    })
                  ) : (
                    <p className="field-help">No relay loads configured yet.</p>
                  )}
                </div>
              </fieldset>

              <label className="toggle-row">
                <span>
                  <strong>Automatic control</strong>
                  <small>Occupancy drives mapped loads</small>
                </span>
                <input
                  type="checkbox"
                  checked={active.auto_control_enabled}
                  onChange={event => patch({ auto_control_enabled: event.target.checked })}
                />
              </label>
              <label className="toggle-row">
                <span>
                  <strong>Zone enabled</strong>
                  <small>Include in person assignment</small>
                </span>
                <input
                  type="checkbox"
                  checked={active.enabled}
                  onChange={event => patch({ enabled: event.target.checked })}
                />
              </label>
              <button type="button" className="danger-text" disabled={saving} onClick={() => run(remove)}>
                <Trash2 size={15} />
                Delete zone
              </button>
            </div>
          ) : loadingZones ? (
            <div className="empty-state" role="status">Loading zones…</div>
          ) : loadError ? (
            <div className="empty-state" role="status">Zones could not be loaded. Use Retry above to reconnect.</div>
          ) : (
            <div className="empty-state">Select a zone to edit its layout and assigned loads.</div>
          )}

          <div className="load-manager">
            <div className="fieldset-head">
              <div>
                <strong className="load-manager-title">
                  Hardware loads ({localRelays.length}/{maxEspRelays})
                </strong>
                <small className="field-help">Configure or add up to {maxEspRelays} ESP32 relay channels.</small>
              </div>
              <button
                type="button"
                className="tiny-button primary"
                disabled={saving || localRelays.length >= maxEspRelays}
                onClick={openNewLoadForm}
              >
                <Plus size={13} />
                Add load
              </button>
            </div>
            {(creatingLoad || editingLoadId !== null) && (
              <div className="load-editor-card">
                <div className="fieldset-head">
                  <strong>{creatingLoad ? "New relay load" : `Edit load #${editingLoadId}`}</strong>
                  <button
                    type="button"
                    className="tiny-icon-button"
                    aria-label="Close load editor"
                    onClick={closeLoadForm}
                  >
                    <X size={14} />
                  </button>
                </div>
                <label>
                  Load name
                  <input
                    value={loadForm.name}
                    onChange={event => setLoadForm(f => ({ ...f, name: event.target.value }))}
                    placeholder="e.g. Ceiling Lights"
                  />
                </label>
                <div className="inline-grid-2">
                  <label>
                    GPIO pin
                    <input
                      type="number"
                      min={0}
                      max={48}
                      value={loadForm.gpio_pin}
                      onChange={event => setLoadForm(f => ({ ...f, gpio_pin: Number(event.target.value) }))}
                    />
                  </label>
                  <label>
                    Wattage (W)
                    <input
                      type="number"
                      min={0}
                      max={10000}
                      step="any"
                      value={loadForm.rated_wattage}
                      onChange={event => setLoadForm(f => ({ ...f, rated_wattage: Number(event.target.value) }))}
                    />
                  </label>
                </div>
                <label>
                  Load type
                  <select
                    value={loadForm.appliance_type}
                    onChange={event => setLoadForm(f => ({ ...f, appliance_type: event.target.value }))}
                  >
                    {applianceTypes.map(kind => (
                      <option key={kind} value={kind}>
                        {kind}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="toggle-row">
                  <span>
                    <strong>Active-LOW relay</strong>
                    <small>Standard optocoupler boards trigger on LOW</small>
                  </span>
                  <input
                    type="checkbox"
                    checked={loadForm.active_low}
                    onChange={event => setLoadForm(f => ({ ...f, active_low: event.target.checked }))}
                  />
                </label>
                {creatingLoad && active && (
                  <label className="toggle-row">
                    <span>
                      <strong>Assign to {active.name}</strong>
                      <small>Automatically add to selected zone</small>
                    </span>
                    <input
                      type="checkbox"
                      checked={loadForm.assignToSelected}
                      onChange={event => setLoadForm(f => ({ ...f, assignToSelected: event.target.checked }))}
                    />
                  </label>
                )}
                {loadFormError && <p className="field-error-text" role="alert">{loadFormError}</p>}
                <div className="load-editor-actions">
                  <button
                    type="button"
                    className="button primary"
                    aria-busy={saving}
                    disabled={saving || Boolean(loadFormError)}
                    onClick={() => run(submitLoadForm)}
                  >
                    {creatingLoad ? "Create load" : "Save load"}
                  </button>
                  {editedLoad && localRelays.length > 1 && (
                    <button
                      type="button"
                      className="danger-text"
                      disabled={saving}
                      onClick={() => run(() => removeLoad(editedLoad))}
                    >
                      <Trash2 size={14} />
                      Delete load
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
