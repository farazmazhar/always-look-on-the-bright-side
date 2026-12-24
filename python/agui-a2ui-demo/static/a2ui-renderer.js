// A minimal A2UI v1.0 renderer for the basic catalog. No framework, no build step.
// Started as a copy of ../../a2ui-demo/static/renderer.js, plus an onWrite hook.
//
// The renderer keeps, per surface:
//   components : Map<id, definition>   (the flat adjacency list the agent sent)
//   data       : object                 (the surface data model)
//   ui         : Map<key, any>          (local widget state: open tabs, modals, touched fields)
// Any change re-renders the surface (batched per task). Focus and caret
// position are restored, so typing into a bound TextField keeps working.

const VERSION = "1.0";

// ---------------------------------------------------------------- JSON Pointer

function unescapeToken(t) {
  return t.replace(/~1/g, "/").replace(/~0/g, "~");
}

function tokens(pointer) {
  if (!pointer || pointer === "/") return [];
  return pointer.replace(/^\//, "").split("/").map(unescapeToken);
}

export function getPointer(obj, pointer) {
  let cur = obj;
  for (const t of tokens(pointer)) {
    if (cur == null || typeof cur !== "object") return undefined;
    cur = cur[t];
  }
  return cur;
}

// Returns the new root (needed when pointer is "/").
export function setPointer(root, pointer, value) {
  const ts = tokens(pointer);
  if (ts.length === 0) return value ?? {};
  let cur = root;
  for (let i = 0; i < ts.length - 1; i++) {
    const t = ts[i];
    if (cur[t] == null || typeof cur[t] !== "object") {
      cur[t] = /^\d+$/.test(ts[i + 1]) ? [] : {};
    }
    cur = cur[t];
  }
  const last = ts[ts.length - 1];
  if (value === null) {
    if (Array.isArray(cur)) cur.splice(Number(last), 1);
    else delete cur[last];
  } else {
    cur[last] = value;
  }
  return root;
}

// Absolute paths start with "/". Others are relative to the template item (base).
function absPath(path, base) {
  if (path.startsWith("/")) return path;
  if (path === "" || path === ".") return base || "/";
  return `${base || ""}/${path}`;
}

// ---------------------------------------------------------------- functions

const isEmpty = (v) =>
  v == null || v === "" || (Array.isArray(v) && v.length === 0);

function formatDate(value, format) {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  if (format === "time") return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (format === "datetime")
    return d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  return d.toLocaleDateString([], { dateStyle: "medium" });
}

function stringify(v) {
  if (v == null) return "";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

const FUNCTIONS = {
  required: ({ value }) => !isEmpty(value),
  email: ({ value }) => isEmpty(value) || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(value)),
  regex: ({ value, pattern }) => isEmpty(value) || new RegExp(pattern).test(String(value)),
  length: ({ value, min, max }) => {
    const n = value == null ? 0 : String(value).length;
    return (min == null || n >= min) && (max == null || n <= max);
  },
  numeric: ({ value, min, max }) => {
    const n = Number(value);
    if (value === "" || value == null || Number.isNaN(n)) return false;
    return (min == null || n >= min) && (max == null || n <= max);
  },
  and: ({ values = [] }) => values.every(Boolean),
  or: ({ values = [] }) => values.some(Boolean),
  not: ({ value }) => !value,
  formatNumber: ({ value, decimals }) =>
    Number(value ?? 0).toLocaleString(undefined, {
      minimumFractionDigits: decimals ?? 0,
      maximumFractionDigits: decimals ?? 2,
    }),
  formatCurrency: ({ value, currency = "USD" }) =>
    Number(value ?? 0).toLocaleString(undefined, { style: "currency", currency }),
  formatDate: ({ value, format }) => formatDate(value, format),
  pluralize: ({ value, one, other }) => (Number(value) === 1 ? one : other),
  openUrl: ({ url }) => {
    if (/^https?:\/\//.test(url)) window.open(url, "_blank", "noopener");
  },
};

// ---------------------------------------------------------------- renderer

let pointerDown = false;
const afterRelease = new Set();
addEventListener("pointerdown", () => (pointerDown = true), true);
for (const type of ["pointerup", "pointercancel"]) {
  addEventListener(type, () => {
    pointerDown = false;
    setTimeout(() => { // after the click event that follows pointerup
      const jobs = [...afterRelease];
      afterRelease.clear();
      jobs.forEach((job) => job());
    });
  }, true);
}

export class A2UIRenderer {
  /**
   * @param {HTMLElement} container where surfaces are appended
   * @param {{onAction?: (msg: object) => void, onWarn?: (text: string) => void,
   *          onChange?: (surfaceId: string) => void,
   *          onWrite?: (path: string, value: any) => void}} hooks
   */
  constructor(container, hooks = {}) {
    this.container = container;
    this.hooks = hooks;
    this.surfaces = new Map();
  }

  // -------------------------------------------------------------- messages

  process(msg) {
    if (msg.version && msg.version !== VERSION) {
      this.#warn(`version ${msg.version} is not ${VERSION}; trying anyway`);
    }
    if (msg.createSurface) return this.#createSurface(msg.createSurface);
    if (msg.updateComponents) return this.#updateComponents(msg.updateComponents);
    if (msg.updateDataModel) return this.#updateDataModel(msg.updateDataModel);
    if (msg.deleteSurface) return this.#deleteSurface(msg.deleteSurface);
    this.#warn(`unknown message: ${Object.keys(msg).join(", ")}`);
  }

  reset() {
    for (const s of this.surfaces.values()) s.el.remove();
    this.surfaces.clear();
  }

  #createSurface({ surfaceId, dataModel, components, sendDataModel }) {
    if (this.surfaces.has(surfaceId)) {
      this.#warn(`createSurface: "${surfaceId}" already exists (send deleteSurface first)`);
      return;
    }
    const el = document.createElement("section");
    el.className = "a2ui-surface";
    el.dataset.surfaceId = surfaceId;
    const tag = document.createElement("div");
    tag.className = "a2ui-surface-tag";
    tag.textContent = surfaceId;
    const body = document.createElement("div");
    body.className = "a2ui-surface-body";
    el.append(tag, body);
    this.container.append(el);

    const s = {
      id: surfaceId,
      components: new Map(),
      data: {},
      ui: new Map(),
      sendDataModel: !!sendDataModel,
      el,
      body,
      pending: false,
    };
    this.surfaces.set(surfaceId, s);
    // Spec: when both are present, the data model is applied first.
    if (dataModel) s.data = structuredClone(dataModel);
    for (const c of components ?? []) s.components.set(c.id, c);
    this.#schedule(s);
  }

  #surfaceOrWarn(surfaceId, kind) {
    let s = this.surfaces.get(surfaceId);
    if (!s) {
      this.#warn(`${kind}: unknown surface "${surfaceId}", creating it implicitly`);
      this.#createSurface({ surfaceId });
      s = this.surfaces.get(surfaceId);
    }
    return s;
  }

  #updateComponents({ surfaceId, components }) {
    const s = this.#surfaceOrWarn(surfaceId, "updateComponents");
    for (const c of components ?? []) {
      if (!c.id || !c.component) {
        this.#warn(`component without id/component: ${JSON.stringify(c).slice(0, 80)}`);
        continue;
      }
      s.components.set(c.id, c);
    }
    this.#schedule(s);
  }

  #updateDataModel({ surfaceId, path = "/", value }) {
    const s = this.#surfaceOrWarn(surfaceId, "updateDataModel");
    s.data = setPointer(s.data, path, value === undefined ? null : structuredClone(value));
    this.#schedule(s);
  }

  #deleteSurface({ surfaceId }) {
    const s = this.surfaces.get(surfaceId);
    if (!s) return;
    s.el.remove();
    this.surfaces.delete(surfaceId);
    this.hooks.onChange?.(surfaceId);
  }

  #warn(text) {
    console.warn("[a2ui]", text);
    this.hooks.onWarn?.(text);
  }

  // -------------------------------------------------------------- values

  resolve(value, ctx) {
    if (value == null || typeof value !== "object") return value;
    if (Array.isArray(value)) return value.map((v) => this.resolve(v, ctx));
    if ("@path" in value) return getPointer(ctx.s.data, absPath(value["@path"], ctx.base));
    if ("@call" in value) return this.call(value, ctx);
    const out = {};
    for (const [k, v] of Object.entries(value)) out[k] = this.resolve(v, ctx);
    return out;
  }

  call({ "@call": name, args = {} }, ctx) {
    if (name === "formatString") return this.#formatString(this.resolve(args.value, ctx), ctx);
    if (name === "@index") return (ctx.index ?? 0) + (args.offset ?? 0);
    const fn = FUNCTIONS[name];
    if (!fn) {
      this.#warn(`unknown function "${name}"`);
      return undefined;
    }
    return fn(this.resolve(args, ctx));
  }

  // "Hello ${/user/name}" and "${name}" (relative) and "${@index}". "\${" escapes.
  #formatString(template, ctx) {
    if (typeof template !== "string") return stringify(template);
    return template.replace(/(\\?)\$\{([^}]*)\}/g, (all, esc, expr) => {
      if (esc) return all.slice(1);
      expr = expr.trim();
      const idx = expr.match(/^@index(?:\(\s*offset\s*:\s*(-?\d+)\s*\))?$/);
      if (idx) return String((ctx.index ?? 0) + Number(idx[1] ?? 0));
      return stringify(getPointer(ctx.s.data, absPath(expr, ctx.base)));
    });
  }

  #write(ctx, binding, value) {
    if (binding && typeof binding === "object" && "@path" in binding) {
      const path = absPath(binding["@path"], ctx.base);
      ctx.s.data = setPointer(ctx.s.data, path, value);
      this.hooks.onWrite?.(path, value);
    } else {
      ctx.s.ui.set(`literal:${ctx.key}`, value); // unbound input: local state only
    }
    this.#schedule(ctx.s);
  }

  #read(ctx, binding) {
    if (binding && typeof binding === "object" && ("@path" in binding || "@call" in binding)) {
      return this.resolve(binding, ctx);
    }
    const local = ctx.s.ui.get(`literal:${ctx.key}`);
    return local !== undefined ? local : binding;
  }

  #failedChecks(def, ctx) {
    const checks = def["@checks"] ?? def.checks ?? [];
    const failed = [];
    for (const chk of checks) {
      let r = this.resolve(chk.condition, ctx);
      if (r && typeof r === "object" && "valid" in r) r = r.valid; // ValidationResult
      if (!r) failed.push(chk.message ?? "Invalid value");
    }
    return failed;
  }

  // -------------------------------------------------------------- rendering

  #schedule(s) {
    if (s.pending) return;
    s.pending = true;
    // Rendering replaces elements. Doing that between press and release would cancel
    // a slider drag, or swallow the click that made a text field lose focus.
    if (pointerDown) {
      afterRelease.add(() => {
        s.pending = false;
        this.#renderSurface(s);
      });
      return;
    }
    // Batch all changes from the current task into one render.
    queueMicrotask(() => {
      s.pending = false;
      this.#renderSurface(s);
    });
  }

  #renderSurface(s) {
    // Remember focus and caret so re-rendering while typing is invisible.
    const active = document.activeElement;
    const focusKey = s.el.contains(active) ? active?.dataset?.key : null;
    const sel =
      focusKey && "selectionStart" in active
        ? [active.selectionStart, active.selectionEnd]
        : null;

    const afterMount = [];
    const root = this.#renderComponent("root", { s, base: "", index: undefined, depth: 0, afterMount });
    s.body.replaceChildren(root);
    afterMount.forEach((f) => f());

    if (focusKey) {
      const el = s.body.querySelector(`[data-key="${CSS.escape(focusKey)}"]`);
      if (el) {
        el.focus({ preventScroll: true });
        try {
          if (sel) el.setSelectionRange(sel[0], sel[1]);
        } catch {
          /* number inputs have no selection API */
        }
      }
    }
    this.hooks.onChange?.(s.id);
  }

  #renderComponent(id, ctx) {
    const def = ctx.s.components.get(id);
    if (!def) {
      // Components may arrive in any order: show a placeholder until it does.
      const ph = document.createElement("div");
      ph.className = "a2ui-placeholder";
      ph.title = `waiting for "${id}"`;
      return ph;
    }
    if (ctx.depth > 40) {
      const err = document.createElement("div");
      err.className = "a2ui-error";
      err.textContent = `nesting too deep at "${id}" (cycle?)`;
      return err;
    }
    const c = { ...ctx, depth: ctx.depth + 1, key: `${id}@${ctx.base}` };
    const render = this[`render${def.component}`];
    let el;
    if (typeof render === "function") {
      el = render.call(this, def, c);
    } else {
      el = document.createElement("div");
      el.className = "a2ui-error";
      el.textContent = `unknown component "${def.component}"`;
    }
    el.classList.add("a2ui", `a2ui-${def.component}`);
    el.dataset.componentId = id;
    const label = def["@accessibility"]?.label;
    if (label) el.setAttribute("aria-label", this.resolve(label, c));
    return el;
  }

  // Static array of ids, or a template {path, componentId} repeated per array item.
  #renderChildren(children, ctx) {
    if (Array.isArray(children)) return children.map((cid) => this.#renderComponent(cid, ctx));
    if (children && typeof children === "object" && children.componentId) {
      const path = absPath(children.path, ctx.base);
      const items = getPointer(ctx.s.data, path);
      if (!Array.isArray(items)) return [];
      return items.map((_, i) =>
        this.#renderComponent(children.componentId, { ...ctx, base: `${path}/${i}`, index: i }),
      );
    }
    return [];
  }

  #field(labelText, control, errors) {
    const wrap = document.createElement("label");
    wrap.className = "a2ui-field";
    if (labelText) {
      const l = document.createElement("span");
      l.className = "a2ui-label";
      l.textContent = labelText;
      wrap.append(l);
    }
    wrap.append(control);
    if (errors?.length) {
      const e = document.createElement("span");
      e.className = "a2ui-check";
      e.textContent = errors[0];
      wrap.append(e);
    }
    return wrap;
  }

  #touched(ctx) {
    return ctx.s.ui.get(`touched:${ctx.key}`);
  }

  #markTouched(ctx) {
    if (!this.#touched(ctx)) {
      ctx.s.ui.set(`touched:${ctx.key}`, true);
      this.#schedule(ctx.s);
    }
  }

  // ---------------- display components

  renderText(def, ctx) {
    const variant = def.variant ?? "body";
    const tag = { h1: "h1", h2: "h2", h3: "h3", h4: "h4", h5: "h5", caption: "small" }[variant] ?? "p";
    const el = document.createElement(tag);
    el.textContent = stringify(this.resolve(def.text, ctx));
    el.dataset.variant = variant;
    return el;
  }

  renderImage(def, ctx) {
    const el = document.createElement("img");
    el.src = this.resolve(def.url, ctx) ?? "";
    el.alt = this.resolve(def.description, ctx) ?? "";
    el.loading = "lazy";
    el.dataset.variant = def.variant ?? "mediumFeature";
    el.style.objectFit = { scaleDown: "scale-down" }[def.fit] ?? def.fit ?? "cover";
    el.onerror = () => el.classList.add("a2ui-broken");
    return el;
  }

  renderIcon(def, ctx) {
    const name = this.resolve(def.name, ctx);
    if (name && typeof name === "object" && name.svgPath) {
      const ns = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(ns, "svg");
      svg.setAttribute("viewBox", "0 0 24 24");
      const p = document.createElementNS(ns, "path");
      p.setAttribute("d", name.svgPath);
      p.setAttribute("fill", "currentColor");
      svg.append(p);
      const wrap = document.createElement("span");
      wrap.append(svg);
      return wrap;
    }
    const el = document.createElement("span");
    el.className = "material-symbols-outlined";
    el.setAttribute("aria-hidden", "true");
    // A2UI icon names are camelCase; Material Symbols ligatures are snake_case.
    el.textContent = String(name ?? "help").replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();
    return el;
  }

  renderVideo(def, ctx) {
    const el = document.createElement("video");
    el.controls = true;
    el.src = this.resolve(def.url, ctx) ?? "";
    const poster = this.resolve(def.posterUrl, ctx);
    if (poster) el.poster = poster;
    return el;
  }

  renderAudioPlayer(def, ctx) {
    const el = document.createElement("audio");
    el.controls = true;
    el.src = this.resolve(def.url, ctx) ?? "";
    return el;
  }

  renderDivider(def) {
    const el = document.createElement("hr");
    el.dataset.axis = def.axis ?? "horizontal";
    return el;
  }

  // ---------------- layout components

  #flex(def, ctx, direction) {
    const el = document.createElement("div");
    el.style.flexDirection = direction;
    const justify = {
      start: "flex-start", end: "flex-end", center: "center", stretch: "stretch",
      spaceBetween: "space-between", spaceAround: "space-around", spaceEvenly: "space-evenly",
    };
    const align = { start: "flex-start", end: "flex-end", center: "center", stretch: "stretch" };
    el.style.justifyContent = justify[def.justify] ?? "flex-start";
    el.style.alignItems = align[def.align] ?? (direction === "row" ? "center" : "stretch");
    el.append(...this.#renderChildren(def.children, ctx));
    return el;
  }

  renderRow(def, ctx) {
    return this.#flex(def, ctx, "row");
  }

  renderColumn(def, ctx) {
    return this.#flex(def, ctx, "column");
  }

  renderList(def, ctx) {
    const el = this.#flex(def, ctx, def.direction === "horizontal" ? "row" : "column");
    el.setAttribute("role", "list");
    for (const child of el.children) child.setAttribute("role", "listitem");
    return el;
  }

  renderCard(def, ctx) {
    const el = document.createElement("div");
    el.append(this.#renderComponent(def.child, ctx));
    return el;
  }

  renderTabs(def, ctx) {
    const el = document.createElement("div");
    const tabs = def.tabs ?? [];
    const sel = Math.min(ctx.s.ui.get(`tab:${ctx.key}`) ?? 0, Math.max(tabs.length - 1, 0));
    const bar = document.createElement("div");
    bar.className = "a2ui-tabbar";
    bar.setAttribute("role", "tablist");
    tabs.forEach((t, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", String(i === sel));
      b.textContent = stringify(this.resolve(t.title, ctx));
      b.onclick = () => {
        ctx.s.ui.set(`tab:${ctx.key}`, i);
        this.#schedule(ctx.s);
      };
      bar.append(b);
    });
    const panel = document.createElement("div");
    panel.className = "a2ui-tabpanel";
    panel.setAttribute("role", "tabpanel");
    if (tabs[sel]) panel.append(this.#renderComponent(tabs[sel].child, ctx));
    el.append(bar, panel);
    return el;
  }

  renderModal(def, ctx) {
    const el = document.createElement("div");
    const openKey = `modal:${ctx.key}`;
    const trigger = this.#renderComponent(def.trigger, ctx);
    trigger.addEventListener("click", () => {
      ctx.s.ui.set(openKey, true);
      this.#schedule(ctx.s);
    });
    const dialog = document.createElement("dialog");
    const close = document.createElement("button");
    close.type = "button";
    close.className = "a2ui-dialog-close";
    close.setAttribute("aria-label", "Close");
    close.textContent = "×";
    close.onclick = () => dialog.close();
    dialog.onclose = () => {
      if (ctx.s.ui.get(openKey)) {
        ctx.s.ui.set(openKey, false);
        this.#schedule(ctx.s);
      }
    };
    dialog.append(close, this.#renderComponent(def.content, ctx));
    el.append(trigger, dialog);
    if (ctx.s.ui.get(openKey)) ctx.afterMount.push(() => dialog.isConnected && dialog.showModal());
    return el;
  }

  // ---------------- interactive components

  renderButton(def, ctx) {
    const el = document.createElement("button");
    el.type = "button";
    el.dataset.variant = def.variant ?? "default";
    el.append(this.#renderComponent(def.child, ctx));
    const failed = this.#failedChecks(def, ctx);
    if (failed.length) {
      el.disabled = true;
      el.title = failed.join("\n");
    }
    el.onclick = () => this.#dispatch(def, ctx);
    return el;
  }

  #dispatch(def, ctx) {
    const action = def.action ?? {};
    if (action.event) {
      const ev = action.event;
      const msg = {
        version: VERSION,
        action: {
          name: ev.name,
          surfaceId: ctx.s.id,
          sourceComponentId: def.id,
          timestamp: new Date().toISOString(),
          context: this.resolve(ev.context ?? {}, ctx),
        },
      };
      if (ev.userMessage) msg.action.userMessage = this.resolve(ev.userMessage, ctx);
      const meta = ctx.s.sendDataModel
        ? { a2uiRendererDataModel: { [ctx.s.id]: structuredClone(ctx.s.data) } }
        : undefined;
      this.hooks.onAction?.(msg, meta);
    } else if (action["@call"] || action.functionCall) {
      this.call(action.functionCall ?? action, ctx); // local function, e.g. openUrl
    }
  }

  renderTextField(def, ctx) {
    const variant = def.variant ?? "shortText";
    const input = document.createElement(variant === "longText" ? "textarea" : "input");
    if (variant === "number") input.type = "number";
    if (variant === "obscured") input.type = "password";
    if (variant === "longText") input.rows = 3;
    input.dataset.key = ctx.key;
    input.placeholder = stringify(this.resolve(def.placeholder, ctx));
    input.value = stringify(this.#read(ctx, def.value));
    input.oninput = () => {
      const v = variant === "number" ? (input.value === "" ? "" : Number(input.value)) : input.value;
      this.#write(ctx, def.value, v);
    };
    input.onblur = () => this.#markTouched(ctx);
    const errors = this.#touched(ctx) ? this.#failedChecks(def, ctx) : [];
    if (errors.length) input.setAttribute("aria-invalid", "true");
    return this.#field(stringify(this.resolve(def.label, ctx)), input, errors);
  }

  renderCheckBox(def, ctx) {
    const wrap = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.dataset.key = ctx.key;
    input.checked = !!this.#read(ctx, def.value);
    input.onchange = () => this.#write(ctx, def.value, input.checked);
    const text = document.createElement("span");
    text.textContent = stringify(this.resolve(def.label, ctx));
    wrap.append(input, text);
    const errors = this.#failedChecks(def, ctx);
    if (errors.length && this.#touched(ctx)) {
      const e = document.createElement("span");
      e.className = "a2ui-check";
      e.textContent = errors[0];
      wrap.append(e);
    }
    input.addEventListener("change", () => this.#markTouched(ctx));
    return wrap;
  }

  renderChoicePicker(def, ctx) {
    const multi = def.variant === "multipleSelection";
    const chips = def.displayStyle === "chips";
    let current = this.#read(ctx, def.value);
    if (!Array.isArray(current)) current = current == null || current === "" ? [] : [current];
    const options = this.resolve(def.options, ctx) ?? [];
    const filterKey = `filter:${ctx.key}`;
    const filter = (ctx.s.ui.get(filterKey) ?? "").toLowerCase();

    const box = document.createElement("div");
    box.className = chips ? "a2ui-chips" : "a2ui-options";
    box.setAttribute("role", multi ? "group" : "radiogroup");

    if (def.filterable) {
      const f = document.createElement("input");
      f.type = "search";
      f.placeholder = "Filter…";
      f.className = "a2ui-filter";
      f.dataset.key = `${ctx.key}#filter`;
      f.value = ctx.s.ui.get(filterKey) ?? "";
      f.oninput = () => {
        ctx.s.ui.set(filterKey, f.value);
        this.#schedule(ctx.s);
      };
      box.append(f);
    }

    const toggle = (val) => {
      let next;
      if (multi) next = current.includes(val) ? current.filter((v) => v !== val) : [...current, val];
      else next = [val];
      this.#write(ctx, def.value, next);
      this.#markTouched(ctx);
    };

    for (const opt of options) {
      const label = stringify(opt.label);
      if (filter && !label.toLowerCase().includes(filter)) continue;
      const on = current.includes(opt.value);
      if (chips) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "a2ui-chip";
        b.setAttribute("aria-pressed", String(on));
        b.textContent = label;
        b.onclick = () => toggle(opt.value);
        box.append(b);
      } else {
        const l = document.createElement("label");
        const input = document.createElement("input");
        input.type = multi ? "checkbox" : "radio";
        input.name = ctx.key;
        input.checked = on;
        input.onchange = () => toggle(opt.value);
        const span = document.createElement("span");
        span.textContent = label;
        l.append(input, span);
        box.append(l);
      }
    }
    const errors = this.#touched(ctx) ? this.#failedChecks(def, ctx) : [];
    const wrap = this.#field(stringify(this.resolve(def.label, ctx)), box, errors);
    // a <label> wrapping several controls would forward clicks oddly; use a div.
    const div = document.createElement("div");
    div.className = wrap.className;
    div.append(...wrap.childNodes);
    return div;
  }

  renderSlider(def, ctx) {
    const min = Number(this.resolve(def.min, ctx) ?? 0);
    const max = Number(this.resolve(def.max, ctx) ?? 100);
    const steps = this.resolve(def.steps, ctx);
    const input = document.createElement("input");
    input.type = "range";
    input.min = min;
    input.max = max;
    input.step = steps ? (max - min) / steps : "any";
    input.dataset.key = ctx.key;
    const value = Number(this.#read(ctx, def.value) ?? min);
    input.value = value;
    const out = document.createElement("output");
    out.textContent = Number.isInteger(value) ? value : value.toFixed(1);
    input.oninput = () => {
      out.textContent = input.value;
      this.#write(ctx, def.value, Number(input.value));
    };
    const row = document.createElement("div");
    row.className = "a2ui-slider-row";
    row.append(input, out);
    return this.#field(stringify(this.resolve(def.label, ctx)), row, []);
  }

  renderDateTimeInput(def, ctx) {
    const date = def.enableDate ?? !def.enableTime;
    const time = !!def.enableTime;
    const input = document.createElement("input");
    input.type = date && time ? "datetime-local" : time ? "time" : "date";
    input.dataset.key = ctx.key;
    const v = stringify(this.#read(ctx, def.value));
    // ISO 8601 in the data model, trimmed to what <input> accepts.
    if (input.type === "date") input.value = v.slice(0, 10);
    else if (input.type === "time") input.value = (v.includes("T") ? v.split("T")[1] : v).slice(0, 5);
    else input.value = v.slice(0, 16);
    const min = this.resolve(def.min, ctx);
    const max = this.resolve(def.max, ctx);
    if (min) input.min = String(min).slice(0, input.type === "date" ? 10 : 16);
    if (max) input.max = String(max).slice(0, input.type === "date" ? 10 : 16);
    input.onchange = () => {
      this.#write(ctx, def.value, input.value);
      this.#markTouched(ctx);
    };
    const errors = this.#touched(ctx) ? this.#failedChecks(def, ctx) : [];
    return this.#field(stringify(this.resolve(def.label, ctx)), input, errors);
  }
}
