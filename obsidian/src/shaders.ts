/** GLSL for the single renderer. Every layer is an instanced batch; sizes are
 * resolved in screen space so both cameras share one implementation. */
const PX = /* glsl */`
uniform vec2 uViewport; // device pixels
uniform float uRatio;   // device pixels per CSS pixel
uniform float uCommunityCap; // CSS pixels
float pxPerUnit(vec4 clip) { return projectionMatrix[1][1] * .5 * uViewport.y / clip.w; }
float coreWorld(float size, float ppu, float minPx, float community) {
  float r = max(size, minPx * uRatio / ppu);
  return community > .5 ? min(r, uCommunityCap * uRatio / ppu) : r;
}
`;
export const nodeVertex = /* glsl */`
${PX}
uniform float uMinPx;
uniform float uGlowExtent;
attribute vec3 iPos;
attribute vec3 iColor;
attribute float iSize;
attribute float iState;  // 0 normal, 1 dimmed, 2 related, 3 hovered, 4 selected
attribute float iKind;   // 0 file, 1 community, 2 ghost, 3 isolated
attribute float iMark;   // 0 none, 1 added, 2 removed, 3 changed
attribute float iAlpha;
varying vec2 vUv; varying vec3 vColor; varying float vState; varying float vKind; varying float vMark; varying float vAlpha; varying float vCorePx;
void main() {
  vec2 corner = position.xy;
  vec4 mv = modelViewMatrix * vec4(iPos, 1.);
  vec4 clip = projectionMatrix * mv;
  float ppu = pxPerUnit(clip);
  float minPx = uMinPx * (iKind == 1. ? 1.9 : iKind == 3. ? .75 : 1.);
  float core = coreWorld(iSize, ppu, minPx, iKind == 1. ? 1. : 0.);
  float extent = core * uGlowExtent;
  mv.xy += corner * extent;
  gl_Position = projectionMatrix * mv;
  vUv = corner * uGlowExtent;
  vColor = iColor; vState = iState; vKind = iKind; vMark = iMark; vAlpha = iAlpha; vCorePx = core * ppu;
}`;
export const nodeFragment = /* glsl */`
uniform float uGlow;   // glow strength (0 disables)
uniform float uLight;  // 1 on light theme
varying vec2 vUv; varying vec3 vColor; varying float vState; varying float vKind; varying float vMark; varying float vAlpha; varying float vCorePx;
float band(float d, float r, float w, float aa) { return smoothstep(r - w - aa, r - w, d) * (1. - smoothstep(r, r + aa, d)); }
void main() {
  float d = length(vUv), aa = 1.4 / max(vCorePx, 1.);
  float dim = vState == 1. ? 1. : 0.;
  float core = 1. - smoothstep(1. - aa, 1. + aa, d);
  vec3 base = mix(vColor, vec3(dot(vColor, vec3(.3, .55, .15))), dim * .55);
  // Luminous core: hot centre, coloured limb.
  vec3 hot = mix(base, vec3(1.), (1. - uLight) * .62 * (1. - smoothstep(0., .72, d)));
  vec3 limb = uLight > .5 ? base * .72 : base;
  vec3 coreColor = mix(hot, limb, smoothstep(.55, 1., d));
  if (vKind == 2.) core *= band(d, 1., .28, aa) * .9; // ghost: hollow
  float glowK = uGlow * (vState >= 2. ? 1.7 : 1.) * (vKind == 1. ? 1.35 : 1.) * (1. - dim * .8);
  float glow = glowK * exp(-d * d * (vKind == 1. ? .55 : .9)) * (1. - core);
  float ring = 0.;
  vec3 ringColor = vec3(1.);
  if (vState == 4.) { ring = band(d, 1.62, .16 + aa, aa); ringColor = uLight > .5 ? vec3(.08, .12, .2) : vec3(1.); }
  else if (vState == 3.) { ring = band(d, 1.5, .1 + aa, aa) * .85; ringColor = mix(base, vec3(1.), .5); }
  float mark = 0.; vec3 markColor = vec3(0.);
  if (vMark > 0.) { mark = band(d, 1.32, .13 + aa, aa); markColor = vMark == 1. ? vec3(.41, .87, .69) : vMark == 2. ? vec3(.9, .67, .45) : vec3(.78, .64, .93); }
  float a = vAlpha * (1. - dim * .8);
  vec3 glowColor = uLight > .5 ? base * .85 : base;
  vec3 color = coreColor * core + glowColor * glow + ringColor * ring + markColor * mark;
  float alpha = core + glow * (uLight > .5 ? .55 : .18) + ring + mark;
  if (alpha < .003) discard;
  gl_FragColor = vec4(color * a, min(alpha, 1.) * a); // premultiplied
}`;
export const nebulaVertex = /* glsl */`
${PX}
attribute float iCollapsed;
attribute vec3 iPos;
attribute vec3 iColor;
attribute float iSize;
attribute float iAlpha;
varying vec2 vUv; varying vec3 vColor; varying float vAlpha;
void main() {
  vec2 corner = position.xy;
  vec4 mv = modelViewMatrix * vec4(iPos, 1.);
  float ppu = pxPerUnit(projectionMatrix * mv);
  float extent = iCollapsed > .5 ? min(iSize, 2.6 * uCommunityCap * uRatio / ppu) : iSize;
  mv.xy += corner * extent;
  gl_Position = projectionMatrix * mv;
  vUv = corner; vColor = iColor; vAlpha = iAlpha;
}`;
export const nebulaFragment = /* glsl */`
uniform float uLight;
varying vec2 vUv; varying vec3 vColor; varying float vAlpha;
void main() {
  float d = length(vUv);
  if (d > 1.) discard;
  float body = pow(1. - smoothstep(0., 1., d), 1.6);
  float rim = smoothstep(.8, .965, d) * (1. - smoothstep(.965, 1., d));
  float a = vAlpha * (body * .6 + rim * .55);
  vec3 c = uLight > .5 ? vColor * .8 : vColor;
  gl_FragColor = vec4(c * a, a * (uLight > .5 ? .9 : .35));
}`;
const BEZIER = /* glsl */`
${PX}
attribute vec3 iA; attribute vec3 iB; attribute float iCurve; attribute vec2 iCut; attribute vec2 iMin; attribute vec2 iCommunity;
vec3 bez(vec3 a, vec3 c, vec3 b, float t) { float u = 1. - t; return u * u * a + 2. * u * t * c + t * t * b; }
vec3 tangent(vec3 a, vec3 c, vec3 b, float t) { return 2. * (1. - t) * (c - a) + 2. * t * (b - c); }
// Screen-space unit direction of the curve at P.
vec2 screenDir(vec4 cp, vec3 P, vec3 T, float len) {
  vec4 q = projectionMatrix * vec4(P + normalize(T + vec3(1e-6)) * max(len, 1.) * .01, 1.);
  vec2 d = q.xy / q.w - cp.xy / cp.w;
  d *= uViewport;
  float l = length(d);
  return l > 1e-6 ? d / l : vec2(1., 0.);
}
void curve(out vec3 A, out vec3 B, out vec3 C, out float len) {
  A = (modelViewMatrix * vec4(iA, 1.)).xyz; B = (modelViewMatrix * vec4(iB, 1.)).xyz;
  vec3 d = B - A; len = length(d);
  vec2 n = length(d.xy) > 1e-5 ? normalize(vec2(-d.y, d.x)) : vec2(0., 1.);
  C = (A + B) * .5 + vec3(n, 0.) * len * iCurve;
}
// Ends stop just outside each endpoint's rendered core (world size or minimum pixels).
void trim(vec3 A, vec3 B, float len, out float t0, out float t1) {
  float pa = pxPerUnit(projectionMatrix * vec4(A, 1.)), pb = pxPerUnit(projectionMatrix * vec4(B, 1.));
  float ca = coreWorld(iCut.x, pa, iMin.x, iCommunity.x) * 1.2 + 2. * uRatio / pa, cb = coreWorld(iCut.y, pb, iMin.y, iCommunity.y) * 1.2 + 3. * uRatio / pb;
  t0 = clamp(ca / max(len, 1e-3), 0., .45); t1 = 1. - clamp(cb / max(len, 1e-3), 0., .45);
}
vec2 toScreen(vec4 c) { return c.xy / c.w * uViewport * .5; }
`;
export const edgeVertex = /* glsl */`
${BEZIER}
attribute vec3 iColorA; attribute vec3 iColorB; attribute float iWidth; attribute float iAlpha; attribute float iDash;
varying float vT; varying float vSide; varying float vW; varying vec3 vColor; varying float vAlpha; varying float vDash; varying float vDist;
void main() {
  float t = position.x, side = position.y;
  vec3 A, B, C; float len; curve(A, B, C, len);
  float t0, t1; trim(A, B, len, t0, t1);
  float tt = mix(t0, t1, t);
  vec3 P = bez(A, C, B, tt);
  vec4 cp = projectionMatrix * vec4(P, 1.);
  vec2 dir = screenDir(cp, P, tangent(A, C, B, tt), len);
  float w = iWidth * uRatio * mix(.38, 1., t); // taper: thin at source, full at target
  cp.xy += vec2(-dir.y, dir.x) * side * (w * .5 + 1.) / (uViewport * .5) * cp.w;
  gl_Position = cp;
  vT = t; vSide = side; vW = w; vColor = mix(iColorA, iColorB, t); vAlpha = iAlpha * mix(.5, 1., t); vDash = iDash;
  vDist = t * length(toScreen(projectionMatrix * vec4(bez(A, C, B, t1), 1.)) - toScreen(projectionMatrix * vec4(bez(A, C, B, t0), 1.)));
}`;
export const edgeFragment = /* glsl */`
uniform float uRatio;
varying float vT; varying float vSide; varying float vW; varying vec3 vColor; varying float vAlpha; varying float vDash; varying float vDist;
void main() {
  float px = abs(vSide) * (vW * .5 + 1.);
  float a = vAlpha * (1. - smoothstep(vW * .5 - .5, vW * .5 + 1., px));
  if (vDash > .5 && fract(vDist / (9. * uRatio)) > .55) discard;
  if (a < .003) discard;
  gl_FragColor = vec4(vColor * a, a);
}`;
export const arrowVertex = /* glsl */`
${BEZIER}
attribute vec3 iColor; attribute float iSize; attribute float iAlpha;
varying vec3 vColor; varying float vAlpha;
void main() {
  vec2 shape = position.xy;
  vec3 A, B, C; float len; curve(A, B, C, len);
  float t0, t1; trim(A, B, len, t0, t1);
  vec3 P = bez(A, C, B, t1);
  vec4 cp = projectionMatrix * vec4(P, 1.);
  vec2 dir = screenDir(cp, P, tangent(A, C, B, t1), len);
  vec2 off = (dir * shape.x + vec2(-dir.y, dir.x) * shape.y) * iSize * uRatio;
  cp.xy += off / (uViewport * .5) * cp.w;
  gl_Position = cp; vColor = iColor; vAlpha = iAlpha;
}`;
export const arrowFragment = /* glsl */`
varying vec3 vColor; varying float vAlpha;
void main() { if (vAlpha < .003) discard; gl_FragColor = vec4(vColor * vAlpha, vAlpha); }`;
export const skyVertex = /* glsl */`
uniform float uRatio;
attribute float aSize; attribute float aBright; attribute vec3 aTint;
varying float vBright; varying vec3 vTint;
void main() {
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
  gl_PointSize = aSize * uRatio; vBright = aBright; vTint = aTint;
}`;
export const skyFragment = /* glsl */`
varying float vBright; varying vec3 vTint;
void main() {
  float d = length(gl_PointCoord - .5) * 2.;
  float a = (1. - smoothstep(.2, 1., d)) * vBright;
  gl_FragColor = vec4(vTint * a, a);
}`;
export const backdropVertex = /* glsl */`
varying vec2 vUv;
void main() { vUv = position.xy * .5 + .5; gl_Position = vec4(position.xy, .999, 1.); }`;
export const backdropFragment = /* glsl */`
uniform vec3 uTop; uniform vec3 uBottom; uniform vec3 uHazeA; uniform vec3 uHazeB; uniform float uAspect;
varying vec2 vUv;
float blob(vec2 p, vec2 c, float r) { vec2 d = (p - c) * vec2(uAspect, 1.); return exp(-dot(d, d) / (r * r)); }
void main() {
  vec3 c = mix(uBottom, uTop, smoothstep(0., 1., vUv.y));
  c += uHazeA * blob(vUv, vec2(.28, .7), .55) + uHazeB * blob(vUv, vec2(.78, .28), .6);
  vec2 v = (vUv - .5) * vec2(uAspect, 1.);
  c *= 1. - .35 * smoothstep(.4, 1.25, length(v));
  gl_FragColor = vec4(c, 1.);
}`;
