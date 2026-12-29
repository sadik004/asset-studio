import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

const VIEWER_BASE_URL = (process.env.ASSET_VIEWER_URL || "http://127.0.0.1:8787").replace(/\/+$/, "");

// Full-bleed viewport slugs (no centered padding; 100vw x 100dvh canvas)
const FULL_BLEED_SLUGS = new Set([
  "splash-cursor",
  "pixel-trail",
  "ribbons",
  "crosshair",
  "blob-cursor",
  "click-spark",
  "cursor-grid",
  "cubes",
  "crystalized-ball",
  "dither-veil",
  "dome-gallery",
  "follow-cursor",
  "ghost-cursor",
  "image-trail",
  "magnet-lines",
  "meta-balls",
  "morph-slider",
  "noise",
  "ripple-distortion",
  "target-cursor",
]);

// Resilient regex anchors for ReplayHost return statement in viewer/app.py
const REPLAY_HOST_RETURN_PRIMARY_RE =
  /return\s+React\.createElement\(\s*Boundary\s*,\s*\{\s*key\s*:\s*(["'])b-\1\s*\+\s*replayKey\s*,\s*fallbackTarget\s*:\s*Comp\s*,\s*fallbackSource\s*:\s*prep\.code\s*\}\s*,\s*React\.createElement\(\s*Comp\s*,\s*Object\.assign\(\s*\{\s*key\s*:\s*(["'])c-\2\s*\+\s*replayKey\s*\}\s*,\s*initialProps\s*\)\s*\)\s*\)\s*;?/;

const REPLAY_HOST_RETURN_FALLBACK_RE =
  /return\s+React\.createElement\(\s*Boundary\s*,[\s\S]*?React\.createElement\(\s*Comp\s*,\s*Object\.assign\(\s*\{\s*key\s*:\s*(["'])c-\1\s*\+\s*replayKey\s*\}\s*,\s*initialProps\s*\)\s*\)\s*\)\s*;?/;

function parseReactBitsId(decoded: string): { category: string; slug: string } {
  const withoutPrefix = decoded.replace(/^reactbits__/, "");
  const sepIdx = withoutPrefix.indexOf("__");
  const rawCat = sepIdx === -1 ? "components" : withoutPrefix.slice(0, sepIdx);
  const rawName = sepIdx === -1 ? withoutPrefix : withoutPrefix.slice(sepIdx + 2);
  const slug = rawName
    .replace(/-(ts|js)-(tw|css)$/i, "")
    .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
    .replace(/[^a-zA-Z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .toLowerCase();
  return { category: rawCat.toLowerCase(), slug };
}

function buildStageStyleTag(params: {
  isFullBleed: boolean;
  theme: "dark" | "light";
  transparentBg: boolean;
}): string {
  const stageBg = params.transparentBg
    ? "transparent"
    : params.theme === "light"
    ? "#F8F8FA"
    : "#06040D";
  const stageFg = params.theme === "light" ? "#0B0A10" : "#F8FAFC";

  if (params.isFullBleed) {
    // No transform or contain: paint on #root so position: fixed cursors remain viewport-anchored
    return `<style id="rb-preview-stage">
html, body {
  width: 100vw !important;
  height: 100vh !important;
  height: 100dvh !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
  scrollbar-width: none !important;
  background: ${stageBg} !important;
  color: ${stageFg} !important;
  display: block !important;
}
html::-webkit-scrollbar, body::-webkit-scrollbar { display: none !important; }
#root {
  position: relative !important;
  width: 100% !important;
  height: 100% !important;
  min-height: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
  display: block !important;
}
#root > * {
  width: 100% !important;
  height: 100% !important;
}
#root canvas {
  display: block;
  width: 100%;
  height: 100%;
}
</style>`;
  }

  return `<style id="rb-preview-stage">
html, body {
  width: 100vw !important;
  height: 100vh !important;
  height: 100dvh !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
  scrollbar-width: none !important;
  background: ${stageBg} !important;
  color: ${stageFg} !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
}
html::-webkit-scrollbar, body::-webkit-scrollbar { display: none !important; }
#root {
  width: 100% !important;
  height: 100% !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  padding: 24px !important;
  box-sizing: border-box !important;
  overflow: hidden !important;
}
#root > * {
  max-width: 100%;
  max-height: 100%;
}
</style>`;
}

function buildGsapShimScriptTag(): string {
  // Self-contained zero-network GSAP + ScrollTrigger + SplitText + useGSAP shim
  // Uses WAAPI with bounded setTimeout safety commit so elements never stay stuck at opacity: 0
  return `<script id="rb-gsap-shim">
(function (global) {
  'use strict';
  if (global.__RB_GSAP_SHIM__) return;

  var EASE_MAP = {
    'none': 'linear',
    'linear': 'linear',
    'power1.out': 'cubic-bezier(0.25, 0.46, 0.45, 0.94)',
    'power1.in': 'cubic-bezier(0.55, 0.085, 0.68, 0.53)',
    'power1.inOut': 'cubic-bezier(0.455, 0.03, 0.515, 0.955)',
    'power2.out': 'cubic-bezier(0.215, 0.61, 0.355, 1)',
    'power2.in': 'cubic-bezier(0.55, 0.055, 0.675, 0.19)',
    'power2.inOut': 'cubic-bezier(0.645, 0.045, 0.355, 1)',
    'power3.out': 'cubic-bezier(0.165, 0.84, 0.44, 1)',
    'power3.in': 'cubic-bezier(0.895, 0.03, 0.685, 0.22)',
    'power3.inOut': 'cubic-bezier(0.77, 0, 0.175, 1)',
    'power4.out': 'cubic-bezier(0.16, 1, 0.3, 1)',
    'power4.in': 'cubic-bezier(0.7, 0, 0.84, 0)',
    'power4.inOut': 'cubic-bezier(0.87, 0, 0.13, 1)',
    'expo.out': 'cubic-bezier(0.16, 1, 0.3, 1)',
    'circ.out': 'cubic-bezier(0.075, 0.82, 0.165, 1)',
    'back.out': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
    'back.inOut': 'cubic-bezier(0.68, -0.55, 0.265, 1.55)',
    'elastic.out': 'cubic-bezier(0.34, 1.56, 0.64, 1)'
  };

  var _activeCtx = null;
  var _allScrollTriggers = [];
  var _tweenRegistry = new WeakMap();
  var _timers = new Set();

  function resolveEase(ease) {
    if (!ease || typeof ease !== 'string') return EASE_MAP['power2.out'];
    var base = ease.replace(/\\([^)]*\\)/, '');
    return EASE_MAP[ease] || EASE_MAP[base] || EASE_MAP['power2.out'];
  }

  function isRefObject(x) {
    return x && typeof x === 'object' && 'current' in x && !('nodeType' in x);
  }

  function unwrapScope(scope) {
    if (!scope) return null;
    if (isRefObject(scope)) return scope.current || null;
    if (typeof scope === 'string') {
      try { return document.querySelector(scope); } catch (_) { return null; }
    }
    return scope.nodeType ? scope : null;
  }

  function resolveTargets(target, scope) {
    if (!target) return [];
    var root = unwrapScope(scope) || (_activeCtx && unwrapScope(_activeCtx.scope)) || document;
    if (Array.isArray(target)) {
      var out = [];
      for (var i = 0; i < target.length; i++) out = out.concat(resolveTargets(target[i], scope));
      return out;
    }
    if (isRefObject(target)) return target.current ? [target.current] : [];
    if (typeof target === 'string') {
      try { return Array.prototype.slice.call(root.querySelectorAll(target)); }
      catch (_) { return []; }
    }
    if (typeof NodeList !== 'undefined' && target instanceof NodeList) {
      return Array.prototype.slice.call(target);
    }
    if (typeof HTMLCollection !== 'undefined' && target instanceof HTMLCollection) {
      return Array.prototype.slice.call(target);
    }
    if (target.nodeType === 1 || target.nodeType === 3) return [target];
    return [];
  }

  function trackInContext(item) {
    if (_activeCtx && item) _activeCtx._items.push(item);
    return item;
  }

  function withUnit(val, unit) {
    return typeof val === 'number' ? val + unit : String(val);
  }

  function extractKeyframe(vars) {
    var kf = {};
    var transforms = [];
    if (!vars || typeof vars !== 'object') return kf;

    if (vars.x !== undefined) transforms.push('translateX(' + withUnit(vars.x, 'px') + ')');
    if (vars.y !== undefined) transforms.push('translateY(' + withUnit(vars.y, 'px') + ')');
    if (vars.z !== undefined) transforms.push('translateZ(' + withUnit(vars.z, 'px') + ')');
    if (vars.xPercent !== undefined) transforms.push('translateX(' + withUnit(vars.xPercent, '%') + ')');
    if (vars.yPercent !== undefined) transforms.push('translateY(' + withUnit(vars.yPercent, '%') + ')');
    if (vars.scale !== undefined) transforms.push('scale(' + vars.scale + ')');
    if (vars.scaleX !== undefined) transforms.push('scaleX(' + vars.scaleX + ')');
    if (vars.scaleY !== undefined) transforms.push('scaleY(' + vars.scaleY + ')');
    if (vars.rotation !== undefined) transforms.push('rotate(' + withUnit(vars.rotation, 'deg') + ')');
    if (vars.rotate !== undefined) transforms.push('rotate(' + withUnit(vars.rotate, 'deg') + ')');
    if (vars.rotationX !== undefined) transforms.push('rotateX(' + withUnit(vars.rotationX, 'deg') + ')');
    if (vars.rotationY !== undefined) transforms.push('rotateY(' + withUnit(vars.rotationY, 'deg') + ')');
    if (vars.skewX !== undefined) transforms.push('skewX(' + withUnit(vars.skewX, 'deg') + ')');
    if (vars.skewY !== undefined) transforms.push('skewY(' + withUnit(vars.skewY, 'deg') + ')');
    if (vars.transformOrigin !== undefined) kf.transformOrigin = vars.transformOrigin;
    if (transforms.length) kf.transform = transforms.join(' ');

    if (vars.autoAlpha !== undefined) {
      var a = Number(vars.autoAlpha);
      kf.opacity = isNaN(a) ? 1 : a;
      kf.visibility = a <= 0 ? 'hidden' : 'visible';
    }
    if (vars.opacity !== undefined) kf.opacity = Number(vars.opacity);
    if (vars.visibility !== undefined) kf.visibility = vars.visibility;
    if (vars.clipPath !== undefined) kf.clipPath = vars.clipPath;
    if (vars.filter !== undefined) kf.filter = vars.filter;
    if (vars.color !== undefined) kf.color = vars.color;
    if (vars.backgroundColor !== undefined) kf.backgroundColor = vars.backgroundColor;
    if (vars.borderRadius !== undefined) kf.borderRadius = withUnit(vars.borderRadius, 'px');
    if (vars.strokeDashoffset !== undefined) kf.strokeDashoffset = String(vars.strokeDashoffset);
    if (vars.strokeDasharray !== undefined) kf.strokeDasharray = String(vars.strokeDasharray);
    return kf;
  }

  function applyStyles(el, styles) {
    if (!el || !el.style || !styles) return;
    var keys = Object.keys(styles);
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i];
      if (styles[k] !== undefined) el.style[k] = String(styles[k]);
    }
  }

  function computeStaggerDelay(stagger, idx, count, el, els) {
    if (!stagger) return 0;
    if (typeof stagger === 'function') {
      var v = Number(stagger(idx, el, els));
      return isNaN(v) ? 0 : v;
    }
    if (typeof stagger === 'number') return stagger * idx;
    var each = stagger.each !== undefined ? stagger.each :
      (stagger.amount !== undefined && count > 1 ? stagger.amount / (count - 1) : 0);
    var from = stagger.from;
    if (from === 'end') return each * (count - 1 - idx);
    if (from === 'center') return each * Math.abs(idx - (count - 1) / 2);
    if (from === 'edges') return each * Math.min(idx, count - 1 - idx);
    if (from === 'random') return each * Math.random() * Math.max(1, count - 1);
    if (typeof from === 'number') return each * Math.abs(idx - from);
    return each * idx;
  }

  function fireScrollTrigger(stCfg, anim) {
    if (!stCfg || typeof stCfg !== 'object') return null;
    var st = {
      trigger: stCfg.trigger || null,
      start: stCfg.start || 'top bottom',
      end: stCfg.end || 'bottom top',
      progress: 1,
      isActive: true,
      direction: 1,
      vars: stCfg,
      animation: anim || null,
      refresh: function () {},
      update: function () {},
      enable: function () {},
      disable: function () {},
      kill: function () {
        var idx = _allScrollTriggers.indexOf(st);
        if (idx >= 0) _allScrollTriggers.splice(idx, 1);
      }
    };
    _allScrollTriggers.push(st);
    trackInContext(st);
    try { if (typeof stCfg.onEnter === 'function') stCfg.onEnter(st); } catch (_) {}
    try { if (typeof stCfg.onToggle === 'function') stCfg.onToggle(st); } catch (_) {}
    try { if (typeof stCfg.onUpdate === 'function') stCfg.onUpdate(st); } catch (_) {}
    return st;
  }

  function runTween(mode, target, fromVars, toVars) {
    var els = resolveTargets(target);
    var cfg = toVars || fromVars || {};
    var durationSec = cfg.duration !== undefined ? Number(cfg.duration) : 0.5;
    if (isNaN(durationSec) || durationSec < 0) durationSec = 0.5;
    var baseDelaySec = cfg.delay !== undefined ? Number(cfg.delay) : 0;
    if (isNaN(baseDelaySec) || baseDelaySec < 0) baseDelaySec = 0;
    var ease = resolveEase(cfg.ease);
    var fromKf = (mode === 'from' || mode === 'fromTo') ? extractKeyframe(fromVars) : null;
    var toKf = mode === 'from' ? { opacity: 1, visibility: 'visible', transform: 'none' } : extractKeyframe(toVars);
    var endKf = Object.assign({}, toKf);
    if (mode === 'from' || mode === 'fromTo') {
      if (endKf.opacity === undefined) endKf.opacity = 1;
      if (endKf.visibility === undefined) endKf.visibility = 'visible';
      if (endKf.transform === undefined) endKf.transform = 'none';
    }
    if (mode === 'from' && fromKf) {
      Object.keys(fromKf).forEach(function (prop) {
        if (endKf[prop] === undefined) {
          if (prop === 'transform') endKf[prop] = 'none';
          else if (prop === 'opacity') endKf[prop] = 1;
          else if (prop === 'visibility') endKf[prop] = 'visible';
          else if (prop === 'filter' || prop === 'clipPath') endKf[prop] = 'none';
        }
      });
    }

    var anims = [];
    var timers = [];
    var killed = false;
    var completed = false;
    var maxEndMs = 0;

    function completeOnce() {
      if (killed || completed) return;
      completed = true;
      for (var j = 0; j < els.length; j++) applyStyles(els[j], endKf);
      if (cfg.clearProps) {
        for (var c = 0; c < els.length; c++) {
          if (cfg.clearProps === 'all') {
            els[c].style.transform = '';
            els[c].style.opacity = '';
            els[c].style.visibility = '';
          } else {
            String(cfg.clearProps).split(',').forEach(function (cp) {
              els[c].style[cp.trim()] = '';
            });
          }
        }
      }
      try { if (typeof cfg.onComplete === 'function') cfg.onComplete(); } catch (_) {}
    }

    try { if (typeof cfg.onStart === 'function') cfg.onStart(); } catch (_) {}

    for (var i = 0; i < els.length; i++) {
      (function (el, idx) {
        if (!el || el.nodeType !== 1) return;
        var delayMs = Math.max(0, (baseDelaySec + computeStaggerDelay(cfg.stagger, idx, els.length, el, els)) * 1000);
        var durMs = Math.max(0, durationSec * 1000);
        var totalMs = delayMs + durMs;
        if (totalMs > maxEndMs) maxEndMs = totalMs;

        var startState = fromKf ? Object.assign({}, fromKf) : null;
        if (startState) applyStyles(el, startState);

        var existing = _tweenRegistry.get(el) || [];
        if (durMs > 0 && typeof el.animate === 'function' && Object.keys(endKf).length) {
          try {
            var kfs = startState ? [startState, endKf] : [endKf];
            var anim = el.animate(kfs, { duration: durMs, delay: delayMs, easing: ease, fill: 'both' });
            anim.onfinish = function () { if (!killed) applyStyles(el, endKf); };
            anims.push(anim);
            existing.push(anim);
            _tweenRegistry.set(el, existing);
          } catch (_) {
            applyStyles(el, endKf);
          }
        } else {
          applyStyles(el, endKf);
        }
      })(els[i], i);
    }

    var safetyDelay = els.length ? Math.min(Math.max(maxEndMs + 120, 60), 3500) : 0;
    var doneTimer = global.setTimeout(function () {
      _timers.delete(doneTimer);
      completeOnce();
    }, safetyDelay);
    timers.push(doneTimer);
    _timers.add(doneTimer);

    var tween = {
      targets: function () { return els; },
      kill: function () {
        killed = true;
        anims.forEach(function (a) { try { a.cancel(); } catch (_) {} });
        timers.forEach(function (t) { global.clearTimeout(t); _timers.delete(t); });
        return tween;
      },
      revert: function () {
        killed = true;
        anims.forEach(function (a) { try { a.cancel(); } catch (_) {} });
        timers.forEach(function (t) { global.clearTimeout(t); _timers.delete(t); });
        els.forEach(function (el) { applyStyles(el, endKf); });
        return tween;
      },
      play: function () { anims.forEach(function (a) { try { a.play(); } catch (_) {} }); return tween; },
      pause: function () { anims.forEach(function (a) { try { a.pause(); } catch (_) {} }); return tween; },
      restart: function () { anims.forEach(function (a) { try { a.currentTime = 0; a.play(); } catch (_) {} }); return tween; },
      progress: function (p) { if (p === 1) completeOnce(); return tween; },
      duration: function () { return durationSec; },
      then: function (fn) { if (typeof fn === 'function') fn(tween); return Promise.resolve(tween); }
    };

    if (cfg.scrollTrigger) tween.scrollTrigger = fireScrollTrigger(cfg.scrollTrigger, tween);
    return trackInContext(tween);
  }

  function setProps(target, vars) {
    var els = resolveTargets(target);
    var kf = extractKeyframe(vars);
    for (var i = 0; i < els.length; i++) {
      applyStyles(els[i], kf);
      if (vars && vars.clearProps === 'all') {
        els[i].style.transform = '';
        els[i].style.opacity = '';
        els[i].style.visibility = '';
      }
    }
    return els;
  }

  function createTimeline(tlVars) {
    tlVars = tlVars || {};
    var children = [];
    var cursor = 0;
    var defaults = tlVars.defaults || {};

    function parsePos(pos) {
      if (pos === undefined || pos === null) return cursor;
      if (typeof pos === 'number') return pos;
      if (pos === '<') return Math.max(0, cursor - 0.1);
      var m = String(pos).match(/^([+-])=([\\d.]+)$/);
      if (m) return Math.max(0, cursor + (m[1] === '-' ? -1 : 1) * parseFloat(m[2]));
      return cursor;
    }

    var tl = {
      to: function (target, vars, pos) {
        var v = Object.assign({}, defaults, vars || {});
        var start = parsePos(pos);
        v.delay = (v.delay || 0) + start;
        children.push(runTween('to', target, null, v));
        cursor = Math.max(cursor, start + (v.duration !== undefined ? v.duration : 0.5));
        return tl;
      },
      from: function (target, vars, pos) {
        var v = Object.assign({}, defaults, vars || {});
        var start = parsePos(pos);
        v.delay = (v.delay || 0) + start;
        children.push(runTween('from', target, v, null));
        cursor = Math.max(cursor, start + (v.duration !== undefined ? v.duration : 0.5));
        return tl;
      },
      fromTo: function (target, fromVars, toVars, pos) {
        var tv = Object.assign({}, defaults, toVars || {});
        var start = parsePos(pos);
        tv.delay = (tv.delay || 0) + start;
        children.push(runTween('fromTo', target, fromVars, tv));
        cursor = Math.max(cursor, start + (tv.duration !== undefined ? tv.duration : 0.5));
        return tl;
      },
      set: function (target, vars) { setProps(target, vars); return tl; },
      add: function (child, pos) {
        if (typeof child === 'function') {
          var t = global.setTimeout(function () { _timers.delete(t); try { child(); } catch (_) {} }, parsePos(pos) * 1000);
          _timers.add(t);
        } else if (child && typeof child.play === 'function') {
          children.push(child);
        }
        return tl;
      },
      call: function (fn, params, pos) {
        var t = global.setTimeout(function () {
          _timers.delete(t);
          try { if (typeof fn === 'function') fn.apply(null, params || []); } catch (_) {}
        }, parsePos(pos) * 1000);
        _timers.add(t);
        return tl;
      },
      addLabel: function () { return tl; },
      play: function () { children.forEach(function (c) { c.play && c.play(); }); return tl; },
      pause: function () { children.forEach(function (c) { c.pause && c.pause(); }); return tl; },
      restart: function () { children.forEach(function (c) { c.restart && c.restart(); }); return tl; },
      reverse: function () { return tl; },
      seek: function () { return tl; },
      progress: function () { return tl; },
      duration: function () { return cursor; },
      kill: function () { children.forEach(function (c) { c.kill && c.kill(); }); return tl; },
      revert: function () { children.forEach(function (c) { c.revert && c.revert(); }); return tl; },
      eventCallback: function () { return tl; },
      then: function (fn) { if (typeof fn === 'function') fn(tl); return Promise.resolve(tl); }
    };

    if (tlVars.scrollTrigger) tl.scrollTrigger = fireScrollTrigger(tlVars.scrollTrigger, tl);
    if (typeof tlVars.onComplete === 'function') {
      var done = global.setTimeout(function () { _timers.delete(done); try { tlVars.onComplete(); } catch (_) {} }, Math.min(cursor * 1000 + 80, 3500));
      _timers.add(done);
    }
    return trackInContext(tl);
  }

  function createContext(fn, scope) {
    var ctx = {
      scope: scope || null,
      _items: [],
      data: [],
      selector: function (sel) { return resolveTargets(sel, scope); },
      add: function (nameOrFn, maybeFn) {
        var cb = typeof nameOrFn === 'function' ? nameOrFn : maybeFn;
        var prev = _activeCtx;
        _activeCtx = ctx;
        try { if (typeof cb === 'function') return cb(ctx); }
        finally { _activeCtx = prev; }
      },
      revert: function () {
        while (ctx._items.length) {
          var item = ctx._items.pop();
          try {
            if (item && typeof item.revert === 'function') item.revert();
            else if (item && typeof item.kill === 'function') item.kill();
          } catch (_) {}
        }
      },
      kill: function () { ctx.revert(); }
    };
    if (typeof fn === 'function') ctx.add(fn);
    return ctx;
  }

  function formatClass(base, idx) {
    if (!base) return '';
    if (base.indexOf('++') !== -1) {
      var clean = base.replace(/\\+\\+/g, '');
      return clean + ' ' + clean + (idx + 1);
    }
    return base;
  }

  function wrapMask(node, enabled) {
    if (!enabled) return node;
    var mask = document.createElement('span');
    mask.className = 'split-mask';
    mask.style.display = 'inline-block';
    mask.style.overflow = 'clip';
    mask.style.verticalAlign = 'top';
    mask.appendChild(node);
    return mask;
  }

  function GSAPSplitText(target, opts) {
    if (!(this instanceof GSAPSplitText)) return new GSAPSplitText(target, opts);
    this.opts = opts || {};
    this.elements = resolveTargets(target);
    this.chars = [];
    this.words = [];
    this.lines = [];
    this._originals = [];
    this._splitAnim = null;
    this.split(this.opts);
    trackInContext(this);
  }

  GSAPSplitText.prototype.split = function (opts) {
    opts = opts || this.opts || {};
    this.revert();
    this.chars = [];
    this.words = [];
    this.lines = [];
    this._originals = [];

    var typeStr = (opts.type || 'chars,words,lines').toLowerCase();
    var wantChars = typeStr.indexOf('char') !== -1;
    var wantWords = typeStr.indexOf('word') !== -1;
    var wantLines = typeStr.indexOf('line') !== -1;
    var maskType = (opts.mask || '').toLowerCase();
    var self = this;

    for (var i = 0; i < this.elements.length; i++) {
      var el = this.elements[i];
      if (!el || el.nodeType !== 1) continue;
      this._originals.push({ el: el, html: el.innerHTML, ariaLabel: el.getAttribute('aria-label') });
      var rawText = el.textContent || '';
      if (!rawText) continue;
      if (opts.aria !== 'none' && !el.getAttribute('aria-label')) {
        el.setAttribute('aria-label', rawText);
      }
      el.innerHTML = '';
      var lineTexts = rawText.split(/\\r?\\n/);

      for (var li = 0; li < lineTexts.length; li++) {
        var lineContainer = el;
        if (wantLines) {
          var lineEl = document.createElement(opts.tag || 'span');
          lineEl.className = ('split-line ' + formatClass(opts.linesClass || '', self.lines.length)).trim();
          lineEl.style.display = 'block';
          self.lines.push(lineEl);
          el.appendChild(wrapMask(lineEl, maskType === 'lines'));
          lineContainer = lineEl;
        }
        var tokens = lineTexts[li].split(/(\\s+)/);
        for (var ti = 0; ti < tokens.length; ti++) {
          var tok = tokens[ti];
          if (!tok) continue;
          if (/^\\s+$/.test(tok)) {
            lineContainer.appendChild(document.createTextNode(tok));
            continue;
          }
          var wordContainer = lineContainer;
          if (wantWords) {
            var wordEl = document.createElement(opts.tag || 'span');
            wordEl.className = ('split-word ' + formatClass(opts.wordsClass || '', self.words.length)).trim();
            wordEl.style.display = 'inline-block';
            wordEl.style.whiteSpace = 'nowrap';
            self.words.push(wordEl);
            lineContainer.appendChild(wrapMask(wordEl, maskType === 'words'));
            wordContainer = wordEl;
          }
          if (wantChars) {
            var chars = Array.from(tok);
            for (var ci = 0; ci < chars.length; ci++) {
              var charEl = document.createElement(opts.tag || 'span');
              charEl.className = ('split-char ' + formatClass(opts.charsClass || '', self.chars.length)).trim();
              charEl.style.display = 'inline-block';
              charEl.textContent = chars[ci];
              self.chars.push(charEl);
              wordContainer.appendChild(wrapMask(charEl, maskType === 'chars'));
            }
          } else {
            wordContainer.appendChild(document.createTextNode(tok));
          }
        }
      }
    }

    if (typeof opts.onSplit === 'function') {
      try {
        var ret = opts.onSplit(self);
        if (ret && (typeof ret.revert === 'function' || typeof ret.kill === 'function')) {
          self._splitAnim = ret;
        }
      } catch (err) {
        console.warn('[rb-gsap-shim] SplitText onSplit error:', err);
      }
    }
    return self;
  };

  GSAPSplitText.prototype.revert = function () {
    if (this._splitAnim) {
      try {
        if (typeof this._splitAnim.revert === 'function') this._splitAnim.revert();
        else if (typeof this._splitAnim.kill === 'function') this._splitAnim.kill();
      } catch (_) {}
      this._splitAnim = null;
    }
    for (var i = 0; i < this._originals.length; i++) {
      var o = this._originals[i];
      if (o && o.el) {
        o.el.innerHTML = o.html;
        if (o.ariaLabel === null) o.el.removeAttribute('aria-label');
        else o.el.setAttribute('aria-label', o.ariaLabel);
      }
    }
    this._originals = [];
    return this;
  };

  GSAPSplitText.create = function (target, opts) {
    return new GSAPSplitText(target, opts);
  };

  var ScrollTrigger = {
    create: function (cfg) { return fireScrollTrigger(cfg, cfg && cfg.animation); },
    getAll: function () { return _allScrollTriggers.slice(); },
    getById: function (id) {
      return _allScrollTriggers.find(function (s) { return s.vars && s.vars.id === id; }) || null;
    },
    refresh: function () { return ScrollTrigger; },
    update: function () { return ScrollTrigger; },
    killAll: function () { _allScrollTriggers.slice().forEach(function (s) { s.kill(); }); _allScrollTriggers = []; },
    kill: function () { ScrollTrigger.killAll(); },
    config: function () {},
    defaults: function () {},
    clearScrollMemory: function () {},
    batch: function (targets, vars) {
      var els = resolveTargets(targets);
      if (vars && typeof vars.onEnter === 'function') { try { vars.onEnter(els); } catch (_) {} }
      return [];
    }
  };

  var gsap = {
    version: '3.13.0-rb-shim',
    registerPlugin: function () { return gsap; },
    defaults: function () { return gsap; },
    config: function () { return gsap; },
    set: setProps,
    to: function (t, v) { return runTween('to', t, null, v); },
    from: function (t, v) { return runTween('from', t, v, null); },
    fromTo: function (t, f, v) { return runTween('fromTo', t, f, v); },
    timeline: createTimeline,
    context: createContext,
    killTweensOf: function (target) {
      var els = resolveTargets(target);
      els.forEach(function (el) {
        var list = _tweenRegistry.get(el);
        if (list) list.forEach(function (a) { try { a.cancel(); } catch (_) {} });
        _tweenRegistry.delete(el);
      });
    },
    delayedCall: function (sec, fn, params) {
      var ms = Math.max(0, (Number(sec) || 0) * 1000);
      var t = global.setTimeout(function () {
        _timers.delete(t);
        try { if (typeof fn === 'function') fn.apply(null, params || []); } catch (_) {}
      }, ms);
      _timers.add(t);
      return { kill: function () { global.clearTimeout(t); _timers.delete(t); } };
    },
    utils: {
      toArray: function (t, s) { return resolveTargets(t, s); },
      clamp: function (min, max, val) {
        var fn = function (v) { return Math.min(max, Math.max(min, v)); };
        return arguments.length >= 3 ? fn(val) : fn;
      },
      mapRange: function (inMin, inMax, outMin, outMax, val) {
        var fn = function (v) { return outMin + ((v - inMin) / (inMax - inMin || 1)) * (outMax - outMin); };
        return arguments.length >= 5 ? fn(val) : fn;
      },
      interpolate: function (a, b, p) { return a + (b - a) * p; },
      random: function (min, max) { return min + Math.random() * (max - min); },
      distribute: function (cfg) {
        cfg = cfg || {};
        var each = cfg.each !== undefined ? Number(cfg.each) : null;
        var amount = cfg.amount !== undefined ? Number(cfg.amount) : 0;
        var from = cfg.from;
        return function (idx, _target, list) {
          var count = (list && list.length) || 1;
          var step = each !== null ? each : (count > 1 ? amount / (count - 1) : 0);
          if (from === 'end') return step * (count - 1 - idx);
          if (from === 'center') return step * Math.abs(idx - (count - 1) / 2);
          if (from === 'edges') return step * Math.min(idx, count - 1 - idx);
          if (from === 'random') return step * Math.random() * Math.max(1, count - 1);
          if (typeof from === 'number') return step * Math.abs(idx - from);
          return step * idx;
        };
      }
    },
    quickTo: function (target, prop) {
      return function (val) {
        var o = {};
        o[prop] = val;
        return setProps(target, o);
      };
    },
    quickSetter: function (target, prop) {
      return function (val) {
        var o = {};
        o[prop] = val;
        return setProps(target, o);
      };
    },
    getProperty: function (target, prop) {
      var els = resolveTargets(target);
      var el = els[0];
      if (!el) return 0;
      if (prop === 'x' || prop === 'y' || prop === 'z') {
        var tf = (global.getComputedStyle && global.getComputedStyle(el).transform) || '';
        if (tf && tf !== 'none' && typeof DOMMatrix !== 'undefined') {
          try {
            var m = new DOMMatrix(tf);
            return prop === 'x' ? m.m41 : prop === 'y' ? m.m42 : m.m43;
          } catch (_) {}
        }
        return 0;
      }
      return global.getComputedStyle ? global.getComputedStyle(el)[prop] : '';
    },
    ticker: {
      get time() { return (global.performance ? global.performance.now() : Date.now()) / 1000; },
      add: function () {},
      remove: function () {},
      lagSmoothing: function () {}
    },
    ScrollTrigger: ScrollTrigger,
    SplitText: GSAPSplitText
  };

  function useGSAP(cb, config) {
    var R = global.React;
    var deps = [];
    var scope = null;
    if (Array.isArray(config)) {
      deps = config;
    } else if (config && typeof config === 'object') {
      if (Array.isArray(config.dependencies)) deps = config.dependencies;
      if (config.scope) scope = config.scope;
    }
    var ctxRef = R && R.useRef ? R.useRef(null) : { current: null };
    if (R && typeof R.useEffect === 'function') {
      R.useEffect(function () {
        var ctx = createContext(function () {
          if (typeof cb === 'function') return cb(ctx);
        }, scope);
        ctxRef.current = ctx;
        return function () {
          try { ctx.revert(); } catch (_) {}
        };
      }, deps);
    } else if (typeof cb === 'function') {
      ctxRef.current = createContext(cb, scope);
    }
    return {
      context: ctxRef.current,
      contextSafe: function (fn) {
        return function () {
          var args = arguments;
          var c = ctxRef.current;
          return c ? c.add(function () { return fn.apply(null, args); }) : fn.apply(null, args);
        };
      }
    };
  }

  global.gsap = gsap;
  global.ScrollTrigger = ScrollTrigger;
  global.SplitText = GSAPSplitText;
  global.GSAPSplitText = GSAPSplitText;
  global.useGSAP = useGSAP;
  global.__RB_GSAP_SHIM__ = {
    gsap: gsap,
    default: gsap,
    ScrollTrigger: ScrollTrigger,
    SplitText: GSAPSplitText,
    useGSAP: useGSAP
  };
})(window);
</script>`;
}

function buildResizeBridgeScriptTag(): string {
  return `<script id="rb-resize-bridge">
(function () {
  if (window.__rbInstallResizeBridge) return;
  window.__rbInstallResizeBridge = true;
  function pulse() {
    var root = document.getElementById("root");
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (root) {
      var canvases = root.querySelectorAll("canvas");
      for (var i = 0; i < canvases.length; i++) {
        var c = canvases[i];
        var rect = c.getBoundingClientRect();
        var w = Math.max(Math.round((rect.width || window.innerWidth) * dpr), 1);
        var h = Math.max(Math.round((rect.height || window.innerHeight) * dpr), 1);
        if ((c.width === 0 || c.height === 0 || (c.width === 300 && c.height === 150)) && w > 0 && h > 0) {
          c.width = w;
          c.height = h;
        }
      }
    }
    try { window.dispatchEvent(new Event("resize")); } catch (_) {}
  }
  if (typeof ResizeObserver !== "undefined") {
    var ro = new ResizeObserver(function () { pulse(); });
    ro.observe(document.documentElement);
    var rootEl = document.getElementById("root");
    if (rootEl) ro.observe(rootEl);
  }
  if (typeof MutationObserver !== "undefined") {
    var r = document.getElementById("root");
    if (r) {
      var mo = new MutationObserver(function () { pulse(); });
      mo.observe(r, { childList: true, subtree: true });
      setTimeout(function () { try { mo.disconnect(); } catch (_) {} }, 5000);
    }
  }
  [0, 100, 350, 1000].forEach(function (ms) { setTimeout(pulse, ms); });
})();
</script>`;
}

function buildRbBridgeSnippet(params: {
  id: string;
  category: string;
  slug: string;
  theme: "dark" | "light";
}): string {
  const cfgJson = JSON.stringify({
    id: params.id,
    category: params.category,
    slug: params.slug,
    theme: params.theme,
    isTextAnim: params.category === "text-animations",
    isBackground: params.category === "backgrounds",
  }).replace(/<\//g, "<\\/");

  return `
          var __rbCfg = ${cfgJson};
          var __rbId = __rbCfg.id || (typeof __COMP_ID__ !== "undefined" ? __COMP_ID__ : "");

          // Runtime demo defaults builder (zero external URLs; offline SVG icons & data URIs)
          var __rbDemoResult = (function(React, category, slug, theme) {
            var h = React.createElement;
            var key = slug.replace(/-/g, "");
            var textTone = theme === "light" ? "text-zinc-900" : "text-white";
            var mutedTone = theme === "light" ? "text-zinc-600" : "text-white/70";
            var headingCls = "text-4xl sm:text-5xl font-extrabold " + textTone + " tracking-tight text-center";
            var bodyCls = "text-2xl sm:text-3xl font-semibold " + textTone + " leading-snug text-center max-w-xl";

            function svgIcon(paths, size) {
              var s = size || 20;
              return h("svg", {
                width: s, height: s, viewBox: "0 0 24 24", fill: "none",
                stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round",
                "aria-hidden": "true"
              }, paths.map(function(d, idx) { return h("path", { key: idx, d: d }); }));
            }

            function svgDataUri(title, subtitle, c1, c2, c3) {
              var svg =
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" width="800" height="600">' +
                '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
                '<stop offset="0%" stop-color="' + c1 + '"/><stop offset="52%" stop-color="' + c2 + '"/><stop offset="100%" stop-color="' + c3 + '"/>' +
                '</linearGradient></defs><rect width="800" height="600" fill="url(#g)"/>' +
                '<circle cx="610" cy="145" r="120" fill="rgba(255,255,255,0.08)"/>' +
                '<circle cx="190" cy="490" r="170" fill="rgba(0,0,0,0.18)"/>' +
                '<text x="56" y="492" fill="rgba(255,255,255,0.96)" font-family="system-ui,sans-serif" font-size="40" font-weight="700">' + title + '</text>' +
                '<text x="56" y="534" fill="rgba(255,255,255,0.72)" font-family="system-ui,sans-serif" font-size="22" font-weight="500">' + subtitle + '</text>' +
                '</svg>';
              return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
            }

            var ICONS = {
              home: function(s) { return svgIcon(["M3 10.5L12 3l9 7.5", "M5 9.5V20h14V9.5", "M9 20v-6h6v6"], s); },
              archive: function(s) { return svgIcon(["M3 5h18v4H3z", "M5 9v10h14V9", "M10 13h4"], s); },
              profile: function(s) { return svgIcon(["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M4 21a8 8 0 0 1 16 0"], s); },
              settings: function(s) { return svgIcon(["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M12 2v3", "M12 19v3", "M4.93 4.93l2.12 2.12", "M16.95 16.95l2.12 2.12", "M2 12h3", "M19 12h3"], s); },
              search: function(s) { return svgIcon(["M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z", "M21 21l-4.35-4.35"], s); },
              spark: function(s) { return svgIcon(["M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8L12 2z"], s); },
              layers: function(s) { return svgIcon(["M12 2l9 5-9 5-9-5 9-5z", "M3 12l9 5 9-5", "M3 17l9 5 9-5"], s); },
              bolt: function(s) { return svgIcon(["M13 2L3 14h8l-1 8 10-12h-8l1-8z"], s); },
              shield: function(s) { return svgIcon(["M12 2l8 4v6c0 5-3.5 9-8 10-4.5-1-8-5-8-10V6l8-4z", "M9 12l2 2 4-4"], s); },
              compass: function(s) { return svgIcon(["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M16.2 7.8l-2 6.4-6.4 2 2-6.4 6.4-2z"], s); }
            };

            var IMG = {
              nebula: svgDataUri("Aura Field", "WebGL Shader System", "#0f0722", "#5227FF", "#B84DFF"),
              iris: svgDataUri("Prism Glass", "Refractive UI Surface", "#111827", "#4F46E5", "#06B6D4"),
              sunset: svgDataUri("Solar Grid", "Kinetic Motion Study", "#1f1028", "#C026D3", "#FB923C"),
              ocean: svgDataUri("Deep Silk", "Fluid Mesh Canvas", "#041625", "#0284C7", "#38BDF8"),
              emerald: svgDataUri("Signal Wave", "Adaptive Design Token", "#05211b", "#059669", "#34D399")
            };

            function demoSurface(badge, title, subtitle) {
              return h("div", {
                className: "flex min-w-[260px] max-w-[340px] flex-col gap-3 rounded-2xl border border-white/15 bg-[#110b20]/90 p-6 text-white shadow-2xl backdrop-blur-md"
              },
                h("span", { className: "w-fit rounded-full border border-violet-400/30 bg-violet-500/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-violet-200" }, badge),
                h("h3", { className: "text-xl font-bold tracking-tight text-white" }, title),
                h("p", { className: "text-sm leading-relaxed text-white/70" }, subtitle)
              );
            }

            if (category === "text-animations") {
              switch (key) {
                case "splittext":
                  return { stripInitial: true, props: { text: "Hello, React Bits!", className: headingCls, delay: 45, duration: 0.7, ease: "power3.out", splitType: "chars", from: { opacity: 0, y: 32 }, to: { opacity: 1, y: 0 }, threshold: 0.05, rootMargin: "0px" } };
                case "blurtext":
                  return { stripInitial: true, props: { text: "Isn't this so cool?", delay: 120, animateBy: "words", direction: "top", className: headingCls } };
                case "circulartext":
                  return { stripInitial: true, props: { text: "REACT*BITS*COMPONENTS*", onHover: "speedUp", spinDuration: 20, size: 220, fontSize: 20, fontWeight: 800, color: theme === "light" ? "#0B0A10" : "#FFFFFF", children: null, className: textTone + " font-extrabold" } };
                case "decryptedtext":
                  return { stripInitial: true, props: { text: "Hover to decrypt this message", speed: 45, maxIterations: 14, animateOn: "view", revealDirection: "center", className: "text-3xl sm:text-4xl font-bold tracking-tight " + textTone, encryptedClassName: "text-3xl sm:text-4xl font-bold tracking-tight text-violet-400" } };
                case "shuffle":
                  return { stripInitial: true, props: { text: "Creative Motion", shuffleDirection: "right", duration: 0.45, animationMode: "evenodd", shuffleTimes: 1, stagger: 0.03, triggerOnHover: true, className: headingCls } };
                case "scrollreveal":
                  return { stripInitial: true, props: { children: "Every word fades cleanly into focus as you explore the canvas.", enableBlur: true, baseOpacity: 0.25, baseRotation: 3, blurStrength: 6, containerClassName: "max-w-xl text-center", textClassName: bodyCls } };
                case "scrollfloat":
                  return { stripInitial: true, props: { children: "Float Into View", animationDuration: 1, ease: "back.inOut(2)", stagger: 0.04, containerClassName: "text-center", textClassName: headingCls } };
                case "texttype":
                  return { stripInitial: true, props: { text: ["Text typing effect", "Built for React apps", "Offline vault ready"], typingSpeed: 65, pauseDuration: 1400, showCursor: true, cursorCharacter: "|", className: "text-3xl sm:text-4xl font-bold " + textTone + " tracking-tight text-center" } };
                case "gradienttext":
                  return { stripInitial: true, props: { children: "Animated Gradient", colors: ["#5227FF", "#FF9FFC", "#B19EEF", "#40ffaa", "#5227FF"], animationSpeed: 6, showBorder: false, className: "text-4xl sm:text-5xl font-extrabold tracking-tight" } };
                case "shinytext":
                  return { stripInitial: true, props: { text: "Just some shiny text!", disabled: false, speed: 3, className: "text-3xl sm:text-5xl font-bold tracking-tight " + mutedTone } };
                case "fuzzytext":
                  return { stripInitial: true, props: { children: "404 NOT FOUND", fontSize: 72, fontWeight: 900, fontFamily: "system-ui, -apple-system, sans-serif", color: theme === "light" ? "#0B0A10" : "#FFFFFF", baseIntensity: 0.18, hoverIntensity: 0.55, enableHover: true, trigger: "always", intro: false } };
                case "glitchtext":
                  return { stripInitial: true, props: { children: "REACT BITS", speed: 1, enableShadows: true, enableOnHover: false, className: headingCls } };
                case "rotatingtext":
                  return { stripInitial: true, props: { texts: ["Creative", "Interactive", "Fluid", "Offline"], mainClassName: "px-4 py-1.5 bg-violet-600 text-white overflow-hidden rounded-xl font-extrabold text-3xl sm:text-4xl justify-center", staggerFrom: "last", staggerDuration: 0.025, rotationInterval: 2000 } };
                case "truefocus":
                  return { stripInitial: true, props: { sentence: "True Focus Motion", manualMode: false, blurAmount: 4, borderColor: "#B84DFF", glowColor: "rgba(184, 77, 255, 0.55)", animationDuration: 0.5, pauseBetweenAnimations: 1.2 } };
                case "countup":
                  return { stripInitial: true, props: { from: 0, to: 1280, separator: ",", direction: "up", duration: 1.6, trigger: "load", className: "text-6xl font-extrabold tabular-nums " + textTone + " tracking-tight" } };
                case "textcursor":
                  return { stripInitial: true, props: { text: "Hello", mode: "stamp", spacing: 72, maxPoints: 7, followMouseDirection: true, randomFloat: true, color: "#B84DFF", fontSize: 30, fontWeight: 700, fontFamily: "system-ui, -apple-system, sans-serif", className: "relative h-full w-full min-h-[280px]" } };
                case "fallingtext":
                  return { stripInitial: true, props: { text: "React Bits is a library of animated components", highlightWords: ["React", "Bits", "animated"], highlightClass: "text-violet-400 font-bold", trigger: "hover", backgroundColor: "transparent", wireframes: false, gravity: 0.65, fontSize: "1.6rem" } };
                default:
                  return { stripInitial: true, props: { text: "Isn't this so cool?!", texts: ["React Bits", "Creative UI", "Motion Ready"], words: ["React", "Bits", "Motion"], children: "React Bits", className: headingCls } };
              }
            }

            switch (key) {
              case "dock":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { icon: ICONS.home(22), label: "Home", onClick: function() {}, active: true },
                      { icon: ICONS.archive(22), label: "Archive", onClick: function() {} },
                      { icon: ICONS.profile(22), label: "Profile", onClick: function() {}, badge: 2 },
                      { icon: ICONS.settings(22), label: "Settings", onClick: function() {} },
                      { icon: ICONS.search(22), label: "Search", onClick: function() {} }
                    ],
                    position: "bottom", theme: theme, panelHeight: 68, baseItemSize: 50, magnification: 70, distance: 200, bounce: true, showLabels: true, showIndicators: true, showBadges: true
                  }
                };
              case "spotlightcard":
                return {
                  stripInitial: true,
                  props: {
                    spotlightColor: "rgba(184, 77, 255, 0.38)", intensity: 0.28, spotlightSize: 280, borderGlow: 0.7, shape: "circle", ambient: false, theme: theme, className: "max-w-[340px] border border-white/10",
                    children: h("div", { className: "flex flex-col gap-3 text-left text-white" },
                      h("div", { className: "flex h-10 w-10 items-center justify-center rounded-xl bg-violet-500/20 text-violet-300" }, ICONS.spark(20)),
                      h("h3", { className: "text-xl font-bold tracking-tight" }, "Spotlight Card"),
                      h("p", { className: "text-sm leading-relaxed text-white/65" }, "Move your cursor across the surface to steer the volumetric edge light."),
                      h("div", { className: "pt-2 text-xs font-medium text-violet-300" }, "Interactive · Pointer Reactive")
                    )
                  }
                };
              case "tiltedcard":
                return {
                  stripInitial: true,
                  props: {
                    imageSrc: IMG.nebula, altText: "Aura Field abstract shader artwork", captionText: "Aura Field · Interactive 3D",
                    containerHeight: "300px", containerWidth: "300px", imageHeight: "300px", imageWidth: "300px",
                    rotateAmplitude: 14, scaleOnHover: 1.06, showTooltip: true, displayOverlayContent: true, glare: 0.35,
                    overlayContent: h("div", { className: "rounded-xl border border-white/20 bg-black/45 px-3 py-1.5 text-xs font-semibold text-white backdrop-blur-md" }, "Aura Field"),
                    children: undefined
                  }
                };
              case "cardswap":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { title: "Aura Field", image: IMG.nebula, icon: ICONS.spark(18), alt: "Aura Field" },
                      { title: "Prism Glass", image: IMG.iris, icon: ICONS.layers(18), alt: "Prism Glass" },
                      { title: "Solar Grid", image: IMG.sunset, icon: ICONS.bolt(18), alt: "Solar Grid" },
                      { title: "Deep Silk", image: IMG.ocean, icon: ICONS.compass(18), alt: "Deep Silk" }
                    ],
                    width: 300, height: 220, cardDistance: 36, verticalDistance: 32, delay: 3200, autoplay: true, pauseOnHover: true, draggable: true, theme: theme
                  }
                };
              case "carousel":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { id: 1, title: "Motion System", description: "Spring-driven transitions tuned for 60fps.", icon: ICONS.spark(18), image: IMG.nebula, alt: "Motion System" },
                      { id: 2, title: "Modular Vault", description: "Zero external runtime fetches required.", icon: ICONS.layers(18), image: IMG.iris, alt: "Modular Vault" },
                      { id: 3, title: "Shader Ready", description: "WebGL backgrounds built for dark UIs.", icon: ICONS.bolt(18), image: IMG.ocean, alt: "Shader Ready" },
                      { id: 4, title: "Accessible", description: "Keyboard & reduced-motion aware.", icon: ICONS.shield(18), image: IMG.emerald, alt: "Accessible" }
                    ],
                    baseWidth: 320, aspectRatio: 1.35, effect: "slide", indicator: "dots", arrows: true, autoplay: false, loop: true, draggable: true, theme: theme
                  }
                };
              case "chromagrid":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { image: IMG.nebula, title: "Aura Field", subtitle: "Shader Study", accent: "#B84DFF", alt: "Aura Field" },
                      { image: IMG.iris, title: "Prism Glass", subtitle: "Refractive UI", accent: "#06B6D4", alt: "Prism Glass" },
                      { image: IMG.sunset, title: "Solar Grid", subtitle: "Kinetic Motion", accent: "#FB923C", alt: "Solar Grid" }
                    ],
                    columns: 3, radius: 260, theme: theme, showInfo: true
                  }
                };
              case "flowingmenu":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { text: "Motion", link: "#motion", image: IMG.nebula, marquee: "Spring Physics · Interactive", meta: "01" },
                      { text: "Shaders", link: "#shaders", image: IMG.iris, marquee: "WebGL · Fluid Mesh", meta: "02" },
                      { text: "Surface", link: "#surface", image: IMG.sunset, marquee: "Glass · Volumetric Light", meta: "03" }
                    ],
                    speed: 14, textColor: "#FFFFFF", bgColor: "#060010", marqueeBgColor: "#FFFFFF", marqueeTextColor: "#060010"
                  }
                };
              case "animatedlist":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { id: "1", icon: ICONS.spark(16), title: "Aurora Shader", description: "Real-time WebGL atmospheric backdrop", meta: "WebGL" },
                      { id: "2", icon: ICONS.layers(16), title: "Spotlight Card", description: "Cursor-tracked volumetric edge glow", meta: "UI" },
                      { id: "3", icon: ICONS.bolt(16), title: "Split Text", description: "Staggered character reveal", meta: "Text" },
                      { id: "4", icon: ICONS.shield(16), title: "Magnet Button", description: "Spring-bound pointer attraction", meta: "Micro" }
                    ],
                    showGradients: true, enableArrowNavigation: true, displayScrollbar: true, theme: theme
                  }
                };
              case "stack":
                return {
                  stripInitial: true,
                  props: {
                    cards: [IMG.nebula, IMG.iris, IMG.sunset, IMG.ocean].map(function(src, idx) {
                      return h("img", { key: idx, src: src, alt: "Card " + (idx + 1), className: "h-full w-full rounded-2xl object-cover select-none pointer-events-none" });
                    }),
                    sendToBackOnClick: true, autoplay: false
                  }
                };
              case "magicbento":
              case "bento":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { id: "a", label: "WebGL", title: "Shader Engine", description: "60fps GPU-accelerated backdrops", visual: "analytics", colSpan: 2, rowSpan: 1 },
                      { id: "b", label: "Motion", title: "Spring Curves", description: "Natural gesture physics", visual: "dashboard", colSpan: 1, rowSpan: 1 },
                      { id: "c", label: "Vault", title: "Offline First", description: "Zero external runtime fetches", visual: "security", colSpan: 1, rowSpan: 1 }
                    ],
                    glowColor: "132, 0, 255", enableBorderGlow: true, enableSpotlight: true, enableStars: true, enableTilt: true, theme: theme
                  }
                };
              case "gooeynav":
              case "pillnav":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { label: "Home", href: "#home", icon: ICONS.home(16) },
                      { label: "Components", href: "#components", icon: ICONS.layers(16) },
                      { label: "Shaders", href: "#shaders", icon: ICONS.spark(16) },
                      { label: "Docs", href: "#docs", icon: ICONS.compass(16) }
                    ],
                    initialActiveIndex: 0, activeHref: "#home", theme: theme
                  }
                };
              case "clickspark":
                return {
                  stripInitial: true,
                  props: {
                    sparkColor: ["#B84DFF", "#38BDF8", "#FFFFFF"],
                    sparkSize: 16,
                    sparkRadius: 42,
                    sparkCount: 10,
                    ring: true,
                    children: h("div", {
                      className: "flex h-full w-full items-center justify-center p-6"
                    }, demoSurface("Interactive", "Click Spark", "Click anywhere on the stage to trigger a spark burst."))
                  }
                };
              case "cursorgrid":
                return {
                  stripInitial: true,
                  props: {
                    color: theme === "light" ? "#5227FF" : "#B84DFF",
                    gridColor: theme === "light" ? "#18181b" : "#ffffff",
                    gridOpacity: 0.14,
                    fillOpacity: 0.12,
                    ambient: 0.25,
                    intro: true,
                    lightMode: theme === "light",
                    children: h("div", {
                      className: "pointer-events-none flex h-full w-full items-center justify-center p-6"
                    }, demoSurface("Interactive", "Cursor Grid", "Move across or click the grid to illuminate cells and ripple pulses."))
                  }
                };
              case "crosshair":
                return {
                  stripInitial: true,
                  props: {
                    color: theme === "light" ? "#0B0A10" : "#B84DFF",
                    thickness: 1.5,
                    opacity: 0.9,
                    showCoordinates: true,
                    targetEffect: "lock",
                    clickPulse: true,
                    hideCursor: false
                  }
                };
              case "targetcursor":
                return {
                  stripInitial: true,
                  props: {
                    targetSelector: ".cursor-target",
                    cursorColor: theme === "light" ? "#0B0A10" : "#FFFFFF",
                    cursorColorOnTarget: "#B84DFF",
                    hideDefaultCursor: false,
                    showLabel: true,
                    clickEffect: true
                  }
                };
              case "magnet":
              case "starborder":
              case "glarehover":
              case "electricborder":
              case "fadecontent":
              case "animatedcontent":
                return {
                  stripInitial: true,
                  props: {
                    children: demoSurface("Interactive", slug.replace(/-/g, " "), "Hover or click to test the live micro-interaction physics.")
                  }
                };
              case "aurora":
                return { stripInitial: false, props: { colorStops: ["#5227FF", "#7CFF67", "#B84DFF"], amplitude: 1.0, blend: 0.5, speed: 0.8 } };
              case "iridescence":
                return { stripInitial: false, props: { color: [0.6, 0.35, 1.0], speed: 1.0, amplitude: 0.1, mouseReact: true } };
              case "silk":
                return { stripInitial: false, props: { speed: 5, scale: 1, color: "#5227FF", noiseIntensity: 1.5, rotation: 0 } };
              case "logoloop":
                return {
                  stripInitial: true,
                  props: {
                    logos: [
                      { node: h("span", { className: "font-semibold tracking-tight " + textTone }, "Vercel"), title: "Vercel", href: "#vercel" },
                      { node: h("span", { className: "font-semibold tracking-tight " + textTone }, "Stripe"), title: "Stripe", href: "#stripe" },
                      { node: h("span", { className: "font-semibold tracking-tight " + textTone }, "Linear"), title: "Linear", href: "#linear" },
                      { node: h("span", { className: "font-semibold tracking-tight " + textTone }, "Figma"), title: "Figma", href: "#figma" },
                      { node: h("span", { className: "font-semibold tracking-tight " + textTone }, "Notion"), title: "Notion", href: "#notion" }
                    ],
                    speed: 80,
                    logoHeight: 28,
                    gap: 40,
                    pauseOnHover: true,
                    scaleOnHover: true
                  }
                };
              case "cubes":
                return {
                  stripInitial: true,
                  props: {
                    gridSize: 8,
                    gap: 0.18,
                    autoAnimate: true,
                    rippleOnClick: true,
                    style: { width: "100%", height: "100%", minHeight: 360 }
                  }
                };
              case "shredder":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { id: "1", title: "Draft Invoice #204", meta: "PDF • 1.2 MB" },
                      { id: "2", title: "Expired API Key", meta: "Secret • Revoked" },
                      { id: "3", title: "Old Meeting Notes", meta: "Doc • Q1 2026" }
                    ],
                    renderItem: function(item) {
                      return h(
                        "div",
                        {
                          className:
                            "flex items-center justify-between rounded-xl border border-white/10 bg-zinc-900/90 px-4 py-3 text-sm shadow-sm"
                        },
                        h("span", { className: "font-medium " + textTone }, item.title),
                        h("span", { className: "text-xs " + mutedTone }, item.meta)
                      );
                    }
                  }
                };
              case "warmtooltip":
                return {
                  stripInitial: true,
                  props: {
                    content: "Copy link to clipboard",
                    shortcut: "⌘C",
                    side: "top",
                    arrow: true,
                    children: h(
                      "button",
                      {
                        type: "button",
                        className:
                          "rounded-lg border border-white/15 bg-white/10 px-4 py-2 text-sm font-medium " +
                          textTone +
                          " hover:bg-white/15 transition-colors cursor-pointer"
                      },
                      "Hover me"
                    )
                  }
                };
              case "linesidebar":
              case "optionwheel":
                return { stripInitial: true, props: {} };
              case "thoughtline":
                return {
                  stripInitial: true,
                  props: {
                    label: "Thinking…",
                    steps: ["Reading context", "Checking layout constraints", "Preparing response"],
                    working: true,
                    collapsible: true,
                    showTimer: true
                  }
                };
              case "curvedinput":
                return {
                  stripInitial: false,
                  props: {
                    placeholder: "Enter your email",
                    buttonText: "Get Started",
                    width: 450,
                    height: 64,
                    bend: 28,
                    theme: theme
                  }
                };
              case "domegallery":
                return {
                  stripInitial: true,
                  props: {
                    images: [
                      { src: IMG.nebula, alt: "Aura Field" },
                      { src: IMG.iris, alt: "Prism Glass" },
                      { src: IMG.sunset, alt: "Solar Grid" },
                      { src: IMG.ocean, alt: "Deep Silk" },
                      { src: IMG.emerald, alt: "Signal Wave" }
                    ],
                    fit: 0.5,
                    grayscale: false
                  }
                };
              case "ditherveil":
                return { stripInitial: false, props: { src: IMG.nebula } };
              case "rippledistortion":
                return { stripInitial: false, props: { src: IMG.ocean } };
              case "morphslider":
                return {
                  stripInitial: true,
                  props: {
                    items: [
                      { image: IMG.nebula, caption: "Aura Field" },
                      { image: IMG.ocean, caption: "Deep Silk" },
                      { image: IMG.iris, caption: "Prism Glass" }
                    ]
                  }
                };
              default:
                return { stripInitial: false, props: { text: "React Bits", theme: theme } };
            }
          })(React, __rbCfg.category, __rbCfg.slug, __rbCfg.theme);

          var __rbDemoDefaults = (__rbDemoResult && __rbDemoResult.props) || {};
          var __rbStripInitial = Boolean(__rbDemoResult && __rbDemoResult.stripInitial);

          function __rbPost(payload) {
            try {
              if (window.parent && window.parent !== window) {
                var targetOrigin = "*";
                try {
                  if (document.referrer) {
                    var refOrigin = new URL(document.referrer).origin;
                    if (refOrigin && refOrigin !== "null") targetOrigin = refOrigin;
                  }
                } catch (_e) {}
                window.parent.postMessage(payload, targetOrigin);
              }
            } catch (_e2) {}
          }

          var __RB_ARRAY_KEYS_RE = /^(colorStops|colors|gradientColors|palette|texts|words|phrases|items|images|urls|labels|steps|options|data)$/i;
          var __RB_TEXT_KEYS_RE = /^(text|label|title|heading|subtitle|description|message|content|placeholder|className|id|name|alt|href|src|url|fontFamily|color|bg|background|backgroundColor|accentColor|stroke|fill|borderColor)$/i;
          var __RB_REMOUNT_PROP_RE = /^(splitType|effect|variant|direction|axis|align|trigger|mode|shape|pattern|easing|ease|text|texts|words|phrases|colorStops|colors|gradientColors|palette|items|images|count|particleCount|gridSize|rows|cols|columns|segments|divisions|layers|density|amount|size|resolution|dpr|useWebGL|webgl|enableMouse|interactive|animate|autoplay|loop|paused|reverse|disabled)$/i;
          var __RB_UNSAFE_KEYS = { __proto__: 1, constructor: 1, prototype: 1 };

          function __rbCoerceValue(k, v) {
            if (v === undefined || v === null) return undefined;
            var def = __rbDemoDefaults[k];
            if (Array.isArray(v)) {
              return v.filter(function(item) { return item !== undefined && item !== null && item !== ""; });
            }
            if (typeof v === "string") {
              var trimmed = v.trim();
              if (trimmed === "") return def !== undefined ? def : undefined;
              if (__RB_ARRAY_KEYS_RE.test(k) || Array.isArray(def)) {
                if (trimmed.charAt(0) === "[" && trimmed.charAt(trimmed.length - 1) === "]") {
                  try {
                    var parsed = JSON.parse(trimmed);
                    if (Array.isArray(parsed)) return parsed;
                  } catch (_e) {}
                }
                var parts = trimmed.split(",").map(function(s) { return s.trim(); }).filter(Boolean);
                return parts.length > 0 ? parts : (def !== undefined ? def : []);
              }
              if ((trimmed === "true" || trimmed === "false") && !__RB_TEXT_KEYS_RE.test(k)) {
                return trimmed === "true";
              }
              if (typeof def === "number" || (!__RB_TEXT_KEYS_RE.test(k) && /^-?\\d+(?:\\.\\d+)?$/.test(trimmed))) {
                var num = Number(trimmed);
                if (isFinite(num)) return num;
                return def !== undefined ? def : undefined;
              }
              return v;
            }
            if (typeof v === "number") return isFinite(v) ? v : (def !== undefined ? def : undefined);
            return v;
          }

          function __rbSanitizeProps(raw) {
            var out = {};
            if (!raw || typeof raw !== "object") return out;
            var keys = Object.keys(raw);
            for (var i = 0; i < keys.length; i++) {
              var k = keys[i];
              if (__RB_UNSAFE_KEYS[k]) continue;
              var coerced = __rbCoerceValue(k, raw[k]);
              if (coerced !== undefined) out[k] = coerced;
            }
            return out;
          }

          function __rbClearErrOverlay() {
            try {
              var el = document.getElementById("err");
              if (el) { el.style.display = "none"; el.textContent = ""; }
            } catch (_e) {}
          }

          var _rbLP = React.useState({});
          var rbLiveProps = _rbLP[0];
          var setRbLiveProps = _rbLP[1];

          var _rbVer = React.useState(0);
          var rbPropVersion = _rbVer[0];
          var setRbPropVersion = _rbVer[1];

          var __rbVerRef = React.useRef(0);
          __rbVerRef.current = rbPropVersion;
          var __rbPrevPropsRef = React.useRef({});
          var __rbRemountTimerRef = React.useRef(null);
          var __rbHasReportedReadyRef = React.useRef(false);

          function __rbShouldRemount(prev, next) {
            if (__rbCfg.isTextAnim) return "immediate";
            var allKeys = Object.create(null);
            Object.keys(prev).forEach(function(k) { allKeys[k] = 1; });
            Object.keys(next).forEach(function(k) { allKeys[k] = 1; });
            var keys = Object.keys(allKeys);
            var mode = "none";
            for (var i = 0; i < keys.length; i++) {
              var k = keys[i];
              var a = prev[k];
              var b = next[k];
              if (a === b) continue;
              if (Array.isArray(a) && Array.isArray(b) && a.length === b.length) {
                var sameArr = true;
                for (var j = 0; j < a.length; j++) { if (a[j] !== b[j]) { sameArr = false; break; } }
                if (sameArr) continue;
              }
              if (typeof b === "boolean" || Array.isArray(b) || typeof a === "boolean" || Array.isArray(a)) {
                return "immediate";
              }
              if (__RB_REMOUNT_PROP_RE.test(k)) {
                mode = (typeof b === "number" && __rbCfg.isBackground) ? "debounced" : "immediate";
                if (mode === "immediate") return "immediate";
              } else if (__rbCfg.isBackground) {
                mode = "debounced";
              }
            }
            return mode;
          }

          function __rbTriggerHardRemount() {
            __rbClearErrOverlay();
            try { if (typeof window.__STOP_ALL_MOTION__ === "function") window.__STOP_ALL_MOTION__(); } catch (_e) {}
            try {
              var root = document.getElementById("root");
              if (root && typeof root.getAnimations === "function") {
                root.getAnimations({ subtree: true }).forEach(function(a) { try { a.cancel(); } catch (_e2) {} });
              }
            } catch (_e3) {}
            setRbPropVersion(function(v) { return v + 1; });
          }

          if (typeof Boundary === "function" && Boundary.prototype && !Boundary.prototype.__rbPatched) {
            Boundary.prototype.__rbPatched = true;
            var __origDidCatch = Boundary.prototype.componentDidCatch;
            Boundary.prototype.componentDidCatch = function(err, info) {
              var msg = (err && err.message) || String(err || "Render error");
              __rbPost({ type: "RB_ERROR", id: __rbId, componentId: __rbId, message: msg });
              if (typeof __origDidCatch === "function") return __origDidCatch.call(this, err, info);
            };
          }

          React.useEffect(function() {
            var raf = window.requestAnimationFrame(function() {
              __rbHasReportedReadyRef.current = true;
              __rbPost({ type: "RB_READY", id: __rbId, componentId: __rbId, version: __rbVerRef.current });
            });
            return function() { window.cancelAnimationFrame(raf); };
          }, [rbPropVersion, replayKey]);

          React.useEffect(function() {
            var __rbKey = __rbCfg.slug.replace(/-/g, "");
            if (__rbKey !== "clickspark" && __rbKey !== "crosshair" && __rbKey !== "cursorgrid" && __rbKey !== "targetcursor" && __rbKey !== "textcursor") return;
            var cancelled = false;
            var timers = [];
            var intervalId = null;
            function stopDemo(ev) {
              if (ev && !ev.isTrusted) return;
              cancelled = true;
              timers.forEach(function(t) { window.clearTimeout(t); });
              timers = [];
              if (intervalId) { window.clearInterval(intervalId); intervalId = null; }
            }
            function firePointer(type, x, y, target) {
              if (cancelled) return;
              try {
                var el = target || document.elementFromPoint(x, y) || document.getElementById("root") || document.body;
                var ev = new PointerEvent(type, {
                  bubbles: true, cancelable: true, view: window,
                  clientX: x, clientY: y, button: 0, buttons: type === "pointerdown" ? 1 : 0,
                  pointerType: "mouse", isPrimary: true
                });
                el.dispatchEvent(ev);
              } catch (_e) {}
            }
            var cx = Math.round(window.innerWidth * 0.5);
            var cy = Math.round(window.innerHeight * 0.5);
            var firstTarget = document.querySelector(".cursor-target, [data-crosshair-target]");
            if (firstTarget) {
              var r = firstTarget.getBoundingClientRect();
              if (r.width > 0 && r.height > 0) {
                cx = Math.round(r.left + r.width / 2);
                cy = Math.round(r.top + r.height / 2);
              }
            }
            var rootEl = document.getElementById("root");
            var stageEl = (rootEl && rootEl.firstElementChild) || rootEl || document.body;
            if (__rbKey === "clickspark") {
              timers.push(window.setTimeout(function() {
                firePointer("pointerdown", cx, cy, stageEl);
                firePointer("pointerup", cx, cy, stageEl);
              }, 220));
            } else if (__rbKey === "textcursor") {
              var tcT = 0;
              timers.push(window.setTimeout(function() {
                if (cancelled) return;
                intervalId = window.setInterval(function() {
                  if (cancelled) return;
                  var rr = stageEl.getBoundingClientRect();
                  if (!rr.width || !rr.height) return;
                  tcT += 0.22;
                  firePointer("pointermove", rr.left + rr.width * (0.5 + 0.28 * Math.sin(tcT)), rr.top + rr.height * (0.5 + 0.2 * Math.sin(tcT * 2)), stageEl);
                }, 45);
              }, 120));
            } else {
              timers.push(window.setTimeout(function() { firePointer("pointermove", Math.round(window.innerWidth * 0.38), Math.round(window.innerHeight * 0.42)); }, 120));
              timers.push(window.setTimeout(function() { firePointer("pointermove", cx, cy, firstTarget); }, 360));
              if (__rbKey === "cursorgrid" || __rbKey === "crosshair") {
                timers.push(window.setTimeout(function() {
                  firePointer("pointerdown", cx, cy, firstTarget);
                  firePointer("pointerup", cx, cy, firstTarget);
                }, 520));
              }
            }
            window.addEventListener("pointermove", stopDemo, { capture: true, passive: true });
            window.addEventListener("pointerdown", stopDemo, { capture: true, passive: true });
            return function() {
              stopDemo();
              window.removeEventListener("pointermove", stopDemo, { capture: true });
              window.removeEventListener("pointerdown", stopDemo, { capture: true });
            };
          }, [rbPropVersion, replayKey]);

          React.useEffect(function() {
            function onRbMsg(ev) {
              var d = ev && ev.data;
              if (typeof d === "string") {
                try { d = JSON.parse(d); } catch (_e) { return; }
              }
              if (!d || typeof d !== "object") return;
              if (d.type === "RB_PING" || d.type === "preview-ping") {
                if (__rbHasReportedReadyRef.current) {
                  __rbPost({ type: "RB_READY", id: __rbId, componentId: __rbId, version: __rbVerRef.current });
                }
                return;
              }
              if (d.type === "RB_REPLAY" || d.type === "preview-replay") {
                if (__rbRemountTimerRef.current) { window.clearTimeout(__rbRemountTimerRef.current); __rbRemountTimerRef.current = null; }
                __rbTriggerHardRemount();
                return;
              }
              if (d.type === "RB_SET_PROPS" && d.props && typeof d.props === "object") {
                var cleanNext = __rbSanitizeProps(d.props);
                var remountMode = __rbShouldRemount(__rbPrevPropsRef.current, cleanNext);
                __rbPrevPropsRef.current = cleanNext;
                setRbLiveProps(cleanNext);
                if (remountMode === "immediate") {
                  if (__rbRemountTimerRef.current) { window.clearTimeout(__rbRemountTimerRef.current); __rbRemountTimerRef.current = null; }
                  __rbTriggerHardRemount();
                } else if (remountMode === "debounced") {
                  if (__rbRemountTimerRef.current) window.clearTimeout(__rbRemountTimerRef.current);
                  __rbRemountTimerRef.current = window.setTimeout(function() {
                    __rbRemountTimerRef.current = null;
                    __rbTriggerHardRemount();
                  }, 120);
                }
              }
            }

            function onWinErr(ev) {
              var msg = (ev && ev.error && ev.error.message) || (ev && ev.message) || "Runtime error";
              if (/ResizeObserver loop|Script error\\.?/i.test(String(msg))) return;
              __rbPost({ type: "RB_ERROR", id: __rbId, componentId: __rbId, message: String(msg) });
            }

            function onWinRej(ev) {
              var reason = ev && ev.reason;
              var msg = (reason && reason.message) || String(reason || "Unhandled promise rejection");
              if (/ResizeObserver loop|Script error\\.?/i.test(String(msg))) return;
              __rbPost({ type: "RB_ERROR", id: __rbId, componentId: __rbId, message: String(msg) });
            }

            window.addEventListener("message", onRbMsg);
            window.addEventListener("error", onWinErr);
            window.addEventListener("unhandledrejection", onWinRej);
            return function() {
              window.removeEventListener("message", onRbMsg);
              window.removeEventListener("error", onWinErr);
              window.removeEventListener("unhandledrejection", onWinRej);
              if (__rbRemountTimerRef.current) { window.clearTimeout(__rbRemountTimerRef.current); __rbRemountTimerRef.current = null; }
            };
          }, []);

          // Exact Prop Precedence: sanitized initialProps < __rbDemoDefaults < rbLiveProps
          var __rbSafeInitialProps = Object.assign({}, initialProps);
          if (__rbStripInitial) {
            ["items", "cards", "slides", "steps", "children"].forEach(function(sk) {
              if (sk in __rbSafeInitialProps) delete __rbSafeInitialProps[sk];
            });
          }

          var __rbMergedProps = Object.assign({}, __rbSafeInitialProps, __rbDemoDefaults, rbLiveProps);
          Object.keys(__rbMergedProps).forEach(function(k) {
            if (__rbMergedProps[k] === "" && __rbDemoDefaults[k] != null && __rbDemoDefaults[k] !== "") {
              __rbMergedProps[k] = __rbDemoDefaults[k];
            }
          });
          Object.keys(__rbDemoDefaults).forEach(function(k) {
            if (__rbDemoDefaults[k] === undefined && !(k in rbLiveProps)) {
              delete __rbMergedProps[k];
            }
          });

          var __rbCompositeKey = replayKey + "-" + rbPropVersion;
          var __rbKey = __rbCfg.slug.replace(/-/g, "");
          var __rbCompEl = React.createElement(Comp, Object.assign({ key: "c-" + __rbCompositeKey }, __rbMergedProps));
          var __rbRenderEl = __rbCompEl;

          if (__rbKey === "crosshair" || __rbKey === "targetcursor") {
            var __rbBtnCls = __rbCfg.theme === "light"
              ? "cursor-target rounded-xl border border-zinc-300 bg-white/80 px-4 py-2 text-xs font-semibold tracking-wide text-zinc-900 shadow-sm backdrop-blur-md transition hover:border-violet-500 hover:bg-violet-50"
              : "cursor-target rounded-xl border border-white/15 bg-white/10 px-4 py-2 text-xs font-semibold tracking-wide text-white backdrop-blur-md transition hover:border-violet-400/60 hover:bg-violet-500/20";
            var __rbStageLabel = __rbKey === "crosshair" ? "Crosshair" : "Target Cursor";
            var __rbStageHint = __rbKey === "crosshair"
              ? "Move across the stage to track coordinates, hover targets to lock."
              : "Move across targets to snap corners; click for squeeze feedback.";
            var __rbStage = React.createElement("div", {
              className: "flex h-full w-full flex-col items-center justify-center gap-5 p-6 select-none"
            },
              React.createElement("div", { className: "flex flex-col items-center gap-2 text-center" },
                React.createElement("span", { className: "rounded-full border border-violet-400/30 bg-violet-500/15 px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-violet-300" }, "Interactive"),
                React.createElement("h3", { className: "text-2xl font-bold tracking-tight " + (__rbCfg.theme === "light" ? "text-zinc-900" : "text-white") }, __rbStageLabel),
                React.createElement("p", { className: "max-w-sm text-sm " + (__rbCfg.theme === "light" ? "text-zinc-600" : "text-white/65") }, __rbStageHint)
              ),
              React.createElement("div", { className: "flex flex-wrap items-center justify-center gap-3" },
                React.createElement("button", { type: "button", className: __rbBtnCls, "data-crosshair-target": "", "data-cursor-label": "Inspect" }, "Inspect"),
                React.createElement("button", { type: "button", className: __rbBtnCls, "data-crosshair-target": "", "data-cursor-label": "Select" }, "Select"),
                React.createElement("button", { type: "button", className: __rbBtnCls, "data-crosshair-target": "", "data-cursor-label": "Deploy" }, "Deploy")
              )
            );
            __rbRenderEl = React.createElement("div", { className: "relative h-full w-full" }, __rbStage, __rbCompEl);
          }

          return React.createElement(
            Boundary,
            { key: "b-" + __rbCompositeKey, fallbackTarget: Comp, fallbackSource: prep.code },
            __rbRenderEl
          );
  `;
}

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  let decoded: string;
  try {
    decoded = decodeURIComponent(id);
  } catch {
    return NextResponse.json({ error: "Invalid component id" }, { status: 400 });
  }
  if (!decoded || !/^[a-zA-Z0-9_.\-]+$/.test(decoded) || decoded === "." || decoded === "..") {
    return NextResponse.json({ error: "Invalid component id" }, { status: 400 });
  }

  const theme = req.nextUrl.searchParams.get("theme") === "light" ? "light" : "dark";
  const transparentBg = req.nextUrl.searchParams.get("bg") === "transparent";

  try {
    const upstream = await fetch(
      `${VIEWER_BASE_URL}/preview/${encodeURIComponent(decoded)}?theme=${theme}`,
      { cache: "no-store", signal: AbortSignal.timeout(8000) },
    );
    if (!upstream.ok) {
      return new NextResponse("Preview unavailable", { status: upstream.status });
    }
    let html = await upstream.text();
    let bridgeStatus = "skipped";

    if (decoded.startsWith("reactbits__")) {
      const { category, slug } = parseReactBitsId(decoded);
      const isFullBleed = category === "backgrounds" || FULL_BLEED_SLUGS.has(slug);

      // 1. Inject zero-network GSAP/ScrollTrigger/SplitText/useGSAP shim at top of <head>
      const gsapTag = buildGsapShimScriptTag();
      if (/<head[^>]*>/i.test(html)) {
        html = html.replace(/<head[^>]*>/i, (m) => `${m}\n${gsapTag}`);
      } else {
        html = `${gsapTag}\n${html}`;
      }

      // 2. Inject full-bleed / centered stage CSS right before </head>
      const stageStyleTag = buildStageStyleTag({ isFullBleed, theme, transparentBg });
      if (/<\/head>/i.test(html)) {
        html = html.replace(/<\/head>/i, () => `${stageStyleTag}\n</head>`);
      } else {
        html = `${stageStyleTag}\n${html}`;
      }

      // 3. Inject resilient RB_SET_PROPS / RB_REPLAY / RB_READY / RB_ERROR bridge + smart demo defaults
      const bridgeSnippet = buildRbBridgeSnippet({ id: decoded, category, slug, theme });
      if (REPLAY_HOST_RETURN_PRIMARY_RE.test(html)) {
        html = html.replace(REPLAY_HOST_RETURN_PRIMARY_RE, () => bridgeSnippet);
        bridgeStatus = "primary";
      } else if (REPLAY_HOST_RETURN_FALLBACK_RE.test(html)) {
        html = html.replace(REPLAY_HOST_RETURN_FALLBACK_RE, () => bridgeSnippet);
        bridgeStatus = "fallback";
      } else {
        bridgeStatus = "failed";
      }

      // 4. Inject ResizeObserver + MutationObserver canvas rescue bridge right before </body>
      const resizeBridgeTag = buildResizeBridgeScriptTag();
      if (/<\/body>/i.test(html)) {
        html = html.replace(/<\/body>/i, () => `${resizeBridgeTag}\n</body>`);
      } else {
        html = `${html}\n${resizeBridgeTag}`;
      }
    }

    return new NextResponse(html, {
      status: 200,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Viewer-Build": upstream.headers.get("x-viewer-build") || "legacy-unknown",
        "X-RB-Bridge-Injected": bridgeStatus,
      },
    });
  } catch {
    return new NextResponse("Preview server unreachable", { status: 502 });
  }
}
