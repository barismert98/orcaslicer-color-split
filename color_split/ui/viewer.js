// SPDX-License-Identifier: GPL-3.0-or-later
// The 3D view shared by the tab and the assembly guide: it draws a scene from view.py with
// WebGL2 and nothing else. `about` lists the pieces and `chunks` holds their corners, three
// uint16 per corner. A piece moves by its `away` vector as the pieces are taken apart.
const FIELD_OF_VIEW = 28 * Math.PI / 180;
const HOME = {yaw: -0.55, pitch: 0.32, zoom: 1, panX: 0, panY: 0};
const PITCH_LIMIT = 1.5;
const ZOOM_RANGE = [0.25, 8];
const DRAG_RADIANS_PER_PIXEL = 0.008;
const CLICK_SLOP_PIXELS = 4;
const DOWEL_KIND = "dowel";
// Pixels: a number's own size, and how large a piece must look to carry its number on itself.
const LABEL_WIDTH = 28, LABEL_HEIGHT = 20, LABEL_FITS_ON = 90;
const LABELS_FROM = 0.25;         // how far apart before the numbers show
const DIMMED = 0.82;              // how much a piece that is not picked fades
const FIT_MARGIN = 1.04;
const UNKNOWN_COLOR = "#9a9a9a";

const MESH_VERTEX = `#version 300 es
in vec3 corner; uniform float side; uniform vec3 shift; uniform mat4 view, lens; out vec3 seen;
void main(){ vec4 p = view * vec4(corner * side + shift, 1.0); seen = p.xyz; gl_Position = lens * p; }`;
const MESH_FRAGMENT = `#version 300 es
precision highp float; in vec3 seen; uniform vec3 color, paper; uniform float fade; out vec4 shown;
void main(){
  vec3 n = normalize(cross(dFdx(seen), dFdy(seen))), eye = normalize(-seen);
  if (dot(n, eye) < 0.0) n = -n;
  float key = max(dot(n, normalize(vec3(-0.45, 0.75, 0.65))), 0.0);
  float fill = max(dot(n, normalize(vec3(0.8, 0.1, 0.5))), 0.0);
  float sky = 0.5 + 0.5 * n.y;
  vec3 lit = color * (0.34 + 0.16 * sky + 0.52 * key + 0.16 * fill);
  float edge = pow(1.0 - max(dot(n, eye), 0.0), 3.0);
  float dark = step(0.5, dot(paper, vec3(0.33)));
  lit = mix(lit, vec3(1.0 - dark), edge * 0.28);
  lit += vec3(0.05) * pow(key, 12.0);
  shown = vec4(mix(lit, paper, fade), 1.0);
}`;
const PICK_FRAGMENT = `#version 300 es
precision highp float; in vec3 seen; uniform vec3 color; out vec4 shown;
void main(){ shown = vec4(color, 1.0 + 0.0 * seen.x); }`;
const LINE_VERTEX = `#version 300 es
in vec3 corner; uniform mat4 view, lens; void main(){ gl_Position = lens * view * vec4(corner, 1.0); }`;
const LINE_FRAGMENT = `#version 300 es
precision highp float; uniform vec3 color; out vec4 shown; void main(){ shown = vec4(color, 1.0); }`;

function rgbOf(hex) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})/i.exec(hex || UNKNOWN_COLOR) || rgbParts(UNKNOWN_COLOR);
  return [m[1], m[2], m[3]].map(v => parseInt(v, 16) / 255);
}
function rgbParts(hex) { return /^#?(..)(..)(..)/.exec(hex); }

function bytesOf(chunks) {
  const parts = chunks.map(c => Uint8Array.from(atob(c), ch => ch.charCodeAt(0)));
  const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { all.set(p, at); at += p.length; }
  return all;
}

// How far piece `p` has moved when the scene is `apart` (0 together, 1 fully apart).
function shiftOf(p, apart) { return p.away.map(v => v * apart); }

// The box around the pieces when the scene is `apart`.
function boundsOf(pieces, apart) {
  const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity];
  for (const p of pieces) {
    const shift = shiftOf(p, apart);
    for (let k = 0; k < 3; k++) {
      low[k] = Math.min(low[k], p.box[0][k] + shift[k]);
      high[k] = Math.max(high[k], p.box[1][k] + shift[k]);
    }
  }
  return {low, high};
}
function middleOf(box) { return box[0].map((v, k) => (v + box[1][k]) / 2); }

// Column-major view matrix looking at `target` from `distance`, z up.
function viewMatrix(cam, target, distance) {
  const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  const right = [cy, sy, 0], up = [-sy * sp, cy * sp, cp], back = [sy * cp, -cy * cp, sp];
  const along = a => -(a[0] * target[0] + a[1] * target[1] + a[2] * target[2]);
  return [right[0], up[0], back[0], 0, right[1], up[1], back[1], 0, right[2], up[2], back[2], 0,
          along(right) + cam.panX, along(up) + cam.panY, along(back) - distance, 1];
}
function lensMatrix(aspect, near, far) {
  const f = 1 / Math.tan(FIELD_OF_VIEW / 2);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
}
function apply(m, p) {
  return [0, 1, 2, 3].map(r => m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r]);
}
// The closest distance at which the whole box stays inside the picture, seen from `cam`.
function fitDistance(cam, box, target, aspect) {
  const turn = viewMatrix({...cam, panX: 0, panY: 0}, target, 0);
  const tanY = Math.tan(FIELD_OF_VIEW / 2), tanX = tanY * aspect;
  let distance = 1;
  for (let i = 0; i < 8; i++) {
    const corner = [0, 1, 2].map(k => (i >> k & 1 ? box.high : box.low)[k]);
    const [x, y, z] = apply(turn, corner);
    distance = Math.max(distance, z + Math.abs(x) / tanX, z + Math.abs(y) / tanY);
  }
  return distance * FIT_MARGIN;
}

// canvas: where to draw. labels: an element over it for the numbers. options.colorOf(filament)
// gives a '#rrggbb'; options.paper() the background; options.onPick(number or null) a click.
function createViewer(canvas, labels, options) {
  const gl = canvas.getContext("webgl2", {antialias: true, alpha: true, preserveDrawingBuffer: true});
  if (!gl) return null;
  const program = (vertex, fragment) => {
    const made = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(kind);
      gl.shaderSource(shader, text); gl.compileShader(shader); gl.attachShader(made, shader);
    }
    gl.bindAttribLocation(made, 0, "corner");
    gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(made));
    const at = {};
    for (const n of ["side", "shift", "view", "lens", "color", "paper", "fade"]) at[n] = gl.getUniformLocation(made, n);
    return {made, at};
  };
  const mesh = program(MESH_VERTEX, MESH_FRAGMENT), pick = program(MESH_VERTEX, PICK_FRAGMENT);
  const line = program(LINE_VERTEX, LINE_FRAGMENT);
  const corners = gl.createBuffer(), lineEnds = gl.createBuffer();
  let about = null, apart = 0, picked = null, cam = {...HOME}, queued = false, sliding = 0;

  function camera(width, height, pieces, spread) {
    const box = boundsOf(pieces, spread), aspect = width / height;
    const target = middleOf([box.low, box.high]);
    const size = Math.hypot(...box.high.map((v, k) => v - box.low[k]));
    const distance = fitDistance(cam, box, target, aspect) / cam.zoom;
    const near = Math.max(distance - size * 1.5, size / 200 + 0.01);
    return {view: viewMatrix(cam, target, distance), lens: lensMatrix(aspect, near, distance + size * 2), distance};
  }
  function drawPieces(shader, eye, pieces, spread, colorOf, fadeOf) {
    gl.useProgram(shader.made);
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.UNSIGNED_SHORT, true, 0, 0);
    gl.uniformMatrix4fv(shader.at.view, false, eye.view);
    gl.uniformMatrix4fv(shader.at.lens, false, eye.lens);
    gl.uniform1f(shader.at.side, about.side);
    gl.uniform3fv(shader.at.paper, rgbOf(options.paper()));
    for (const p of pieces) {
      const shift = shiftOf(p, spread);
      gl.uniform3fv(shader.at.shift, about.origin.map((v, k) => v + shift[k]));
      gl.uniform1f(shader.at.fade, fadeOf(p));
      for (const run of p.runs) {
        gl.uniform3fv(shader.at.color, colorOf(p, run));
        gl.drawArrays(gl.TRIANGLES, run.first * 3, run.count * 3);
      }
    }
  }
  const realColor = (p, run) => rgbOf(options.colorOf(run.filament));
  const isPicked = p => p.number === picked && (picked !== 0 || p.kind !== DOWEL_KIND);
  const fadeOf = p => picked === null || isPicked(p) ? 0 : DIMMED;

  // Lines from where a piece sits to where it has been taken, as in a printed assembly drawing.
  function drawTrails(eye) {
    const ends = [];
    for (const p of about.pieces) {
      if (p.kind === DOWEL_KIND || !p.away.some(v => v)) continue;
      const from = middleOf(p.box), shift = shiftOf(p, apart);
      ends.push(...from, ...from.map((v, k) => v + shift[k]));
    }
    if (!ends.length || apart < 0.02) return;
    gl.useProgram(line.made);
    gl.bindBuffer(gl.ARRAY_BUFFER, lineEnds);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(ends), gl.DYNAMIC_DRAW);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.uniformMatrix4fv(line.at.view, false, eye.view);
    gl.uniformMatrix4fv(line.at.lens, false, eye.lens);
    gl.uniform3fv(line.at.color, [0.5, 0.5, 0.5]);
    gl.drawArrays(gl.LINES, 0, ends.length / 3);
  }
  function clear(width, height) {
    gl.viewport(0, 0, width, height);
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  }
  function fitCanvas() {
    const scale = window.devicePixelRatio || 1;
    const width = Math.max(1, Math.round(canvas.clientWidth * scale)), height = Math.max(1, Math.round(canvas.clientHeight * scale));
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
  }
  function placeLabels(eye) {
    if (!labels) return;
    const shown = apart >= LABELS_FROM ? about.pieces.filter(p => p.kind === "color") : [];
    while (labels.children.length > shown.length) labels.lastChild.remove();
    while (labels.children.length < shown.length) labels.appendChild(document.createElement("span"));
    const taken = [];
    shown.forEach((p, i) => {
      const tag = labels.children[i];
      tag.textContent = "#" + p.number;
      tag.className = picked === null || isPicked(p) ? "" : "faint";
      const at = labelPlace(p, eye, taken);
      taken.push(at);
      tag.style.left = at[0] + "px";
      tag.style.top = at[1] + "px";
    });
  }
  // Beside a small piece, in the direction it came out if no other number is there yet, so
  // that a number never covers what it names. A large piece carries its number on itself.
  function labelPlace(p, eye, taken) {
    const shift = shiftOf(p, apart), low = p.box[0], high = p.box[1];
    const onScreen = at => {
      const [x, y, , w] = apply(eye.lens, apply(eye.view, at.map((v, k) => v + shift[k])));
      return [(x / w * 0.5 + 0.5) * canvas.clientWidth, (0.5 - y / w * 0.5) * canvas.clientHeight];
    };
    const seen = [0, 1, 2, 3, 4, 5, 6, 7].map(n => onScreen(low.map((v, k) => n >> k & 1 ? high[k] : v)));
    const left = Math.min(...seen.map(s => s[0])), right = Math.max(...seen.map(s => s[0]));
    const top = Math.min(...seen.map(s => s[1])), bottom = Math.max(...seen.map(s => s[1]));
    const middle = [(left + right) / 2, (top + bottom) / 2];
    if (Math.min(right - left, bottom - top) > LABEL_FITS_ON) return middle;
    const start = onScreen(middleOf(p.box)), end = onScreen(middleOf(p.box).map((v, k) => v + p.away[k]));
    const outward = [end[0] - start[0], end[1] - start[1]], length = Math.hypot(...outward);
    const sides = [[1, 0], [0, 1], [-1, 0], [0, -1]];
    if (length > 1) sides.sort((a, b) => (b[0] - a[0]) * outward[0] + (b[1] - a[1]) * outward[1]);
    const places = sides.map(([x, y]) => [
      middle[0] + x * ((right - left) / 2 + LABEL_WIDTH * 0.6),
      middle[1] + y * ((bottom - top) / 2 + LABEL_HEIGHT * 0.7)]);
    const free = at => taken.every(t => Math.abs(t[0] - at[0]) > LABEL_WIDTH || Math.abs(t[1] - at[1]) > LABEL_HEIGHT);
    return places.find(free) || places[0];
  }
  function draw() {
    queued = false;
    fitCanvas();
    clear(canvas.width, canvas.height);
    if (!about) { if (labels) labels.innerHTML = ""; return; }
    const eye = camera(canvas.width, canvas.height, about.pieces, apart);
    drawPieces(mesh, eye, about.pieces, apart, realColor, fadeOf);
    drawTrails(eye);
    placeLabels(eye);
  }
  function redraw() { if (!queued) { queued = true; requestAnimationFrame(draw); } }

  // The number of the piece under a point of the page, or null.
  function pieceAt(event) {
    if (!about) return null;
    const box = canvas.getBoundingClientRect();
    const x = Math.floor((event.clientX - box.left) / box.width * canvas.width);
    const y = canvas.height - 1 - Math.floor((event.clientY - box.top) / box.height * canvas.height);
    clear(canvas.width, canvas.height);
    const eye = camera(canvas.width, canvas.height, about.pieces, apart);
    const order = about.pieces;
    drawPieces(pick, eye, order, apart, p => {
      const n = order.indexOf(p) + 1;
      return [(n & 255) / 255, (n >> 8 & 255) / 255, 0];
    }, () => 0);
    const pixel = new Uint8Array(4);
    gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
    draw();
    // Edges are blended by the antialiasing, so an odd color there counts as nothing.
    const found = pixel[3] === 255 ? order[pixel[0] + 256 * pixel[1] - 1] : null;
    return found ? found.number : null;
  }

  const held = new Map();
  let travelled = 0, pinch = 0;
  canvas.addEventListener("pointerdown", e => {
    canvas.setPointerCapture(e.pointerId);
    held.set(e.pointerId, [e.clientX, e.clientY]);
    if (held.size === 1) travelled = 0;
    pinch = 0;
  });
  canvas.addEventListener("pointermove", e => {
    const last = held.get(e.pointerId);
    if (!last) return;
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    held.set(e.pointerId, [e.clientX, e.clientY]);
    travelled += Math.hypot(dx, dy);
    if (held.size > 1) {
      const [a, b] = [...held.values()], gap = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (pinch) zoomBy(gap / pinch);
      pinch = gap;
    } else if (e.buttons & 6 || e.shiftKey) {
      const reach = about ? camera(canvas.width, canvas.height, about.pieces, apart).distance : 1;
      const perPixel = 2 * reach * Math.tan(FIELD_OF_VIEW / 2) / canvas.clientHeight;
      cam.panX += dx * perPixel; cam.panY -= dy * perPixel;
    } else {
      cam.yaw -= dx * DRAG_RADIANS_PER_PIXEL;
      cam.pitch = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, cam.pitch + dy * DRAG_RADIANS_PER_PIXEL));
    }
    redraw();
  });
  const release = e => {
    const clicked = held.delete(e.pointerId) && !held.size && travelled < CLICK_SLOP_PIXELS && e.type === "pointerup" && e.button === 0;
    if (clicked && options.onPick) options.onPick(pieceAt(e));
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("wheel", e => { e.preventDefault(); zoomBy(Math.exp(-e.deltaY * 0.0012)); redraw(); }, {passive: false});
  function zoomBy(factor) { cam.zoom = Math.max(ZOOM_RANGE[0], Math.min(ZOOM_RANGE[1], cam.zoom * factor)); }
  new ResizeObserver(redraw).observe(canvas);

  return {
    // Show a scene; keepView leaves the camera where the user turned it.
    load(scene, chunks, keepView) {
      about = scene; picked = null;
      gl.bindBuffer(gl.ARRAY_BUFFER, corners);
      gl.bufferData(gl.ARRAY_BUFFER, bytesOf(chunks), gl.STATIC_DRAW);
      if (!keepView) cam = {...HOME};
      redraw();
    },
    clear() { about = null; redraw(); },
    get about() { return about; },
    get apart() { return apart; },
    setApart(value) { sliding++; apart = value; redraw(); },
    // Move once to `value`; `moved` hears every step so a slider can follow.
    slideTo(value, milliseconds, moved) {
      const from = apart, began = performance.now(), mine = ++sliding;
      const step = now => {
        if (mine !== sliding) return;
        const t = Math.min(1, (now - began) / milliseconds), eased = 1 - Math.pow(1 - t, 3);
        apart = from + (value - from) * eased;
        draw(); moved(apart);
        if (t < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    },
    highlight(number) { picked = number; redraw(); },
    home() { cam = {...HOME}; redraw(); },
    redraw,
    redrawNow: draw,
    // A picture of the pieces `wanted` picks, alone, as a data URL; the view itself is untouched.
    picture(wanted, pixels) {
      const chosen = about ? about.pieces.filter(wanted) : [];
      if (!chosen.length) return "";
      const kept = cam, before = [canvas.width, canvas.height];
      cam = {...HOME};
      canvas.width = canvas.height = pixels;
      clear(pixels, pixels);
      drawPieces(mesh, camera(pixels, pixels, chosen, 0), chosen, 0, realColor, () => 0);
      const url = canvas.toDataURL("image/png");
      cam = kept;
      [canvas.width, canvas.height] = before;
      draw();
      return url;
    }
  };
}
