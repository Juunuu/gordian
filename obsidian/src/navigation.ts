import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import type { Vec } from './atlas';
export type CameraState = { spatial: boolean; target: Vec; distance: number; direction: Vec };
const FOV = 40, TILT = THREE.MathUtils.degToRad(52), HALF = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
const ease = (p: number) => p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
type Flight = { start: number; duration: number; from: { target: THREE.Vector3; q: THREE.Quaternion; distance: number }; to: { target: THREE.Vector3; q: THREE.Quaternion; distance: number }; done?: () => void };
/** One coordinate space, two cameras. 2D is an orthographic top-down map; 3D is a
 * perspective orbit around the disc normal. Transitions preserve visible scale. */
export class Navigation {
    readonly perspective = new THREE.PerspectiveCamera(FOV, 1, 1, 60000);
    readonly orthographic = new THREE.OrthographicCamera(-1, 1, 1, -1, -30000, 30000);
    readonly controls: OrbitControls;
    private spatialMode = false;
    private flight: Flight | null = null;
    private aspect = 1;
    private height = 1;
    private width = 1;
    /** Distance-equivalent scale shared by both cameras (perspective distance to target). */
    private distance = 900;
    constructor(canvas: HTMLCanvasElement, private changed: () => void, private reduced: () => boolean) {
        this.perspective.up.set(0, 0, 1);
        this.orthographic.up.set(0, 1, 0);
        this.orthographic.position.set(0, 0, 10000);
        this.controls = new OrbitControls(this.orthographic, canvas);
        Object.assign(this.controls, { enableDamping: true, dampingFactor: .14, screenSpacePanning: true, zoomToCursor: true, zoomSpeed: 1.1, rotateSpeed: .6 });
        this.controls.addEventListener('change', this.onChange);
        this.controls.addEventListener('start', this.cancel);
        this.configure(false);
        this.apply();
    }
    get camera(): THREE.PerspectiveCamera | THREE.OrthographicCamera { return this.spatialMode ? this.perspective : this.orthographic; }
    get spatial() { return this.spatialMode; }
    get animating() { return !!this.flight; }
    private onChange = () => { if (!this.flight) this.capture(); this.changed(); };
    private cancel = () => { this.flight = null; };
    /** Reads the controls' camera back into the shared scale. */
    private capture() {
        if (this.spatialMode) this.distance = this.perspective.position.distanceTo(this.controls.target);
        else this.distance = 100 / (this.orthographic.zoom * HALF);
    }
    private configure(spatial: boolean) {
        this.spatialMode = spatial;
        const c = this.controls;
        c.object = spatial ? this.perspective : this.orthographic;
        c.enableRotate = spatial;
        c.mouseButtons.LEFT = spatial ? THREE.MOUSE.ROTATE : THREE.MOUSE.PAN;
        c.mouseButtons.RIGHT = THREE.MOUSE.PAN;
        c.touches.ONE = spatial ? THREE.TOUCH.ROTATE : THREE.TOUCH.PAN;
        c.minDistance = 8; c.maxDistance = 40000; c.minZoom = .004; c.maxZoom = 400;
        c.maxPolarAngle = THREE.MathUtils.degToRad(88);
    }
    resize(w: number, h: number) {
        this.aspect = Math.max(.01, w / Math.max(h, 1)); this.height = h; this.width = w;
        this.perspective.aspect = this.aspect; this.perspective.updateProjectionMatrix();
        Object.assign(this.orthographic, { left: -100 * this.aspect, right: 100 * this.aspect, top: 100, bottom: -100 });
        this.orthographic.updateProjectionMatrix();
    }
    /** Device-independent CSS pixels per world unit at the target. */
    pxPerUnit() { return this.height / (2 * HALF * this.distance); }
    private topDown() { return new THREE.Quaternion(); }
    private tilted(direction?: THREE.Vector3) {
        const dummy = new THREE.PerspectiveCamera(); dummy.up.set(0, 0, 1);
        dummy.position.copy(direction ?? new THREE.Vector3(0, -Math.sin(TILT), Math.cos(TILT))); dummy.lookAt(0, 0, 0);
        return dummy.quaternion.clone();
    }
    private current() { return { target: this.controls.target.clone(), q: this.spatialMode ? this.perspective.quaternion.clone() : this.topDown(), distance: this.distance }; }
    /** Writes target/orientation/distance into whichever camera is active. */
    private apply(q?: THREE.Quaternion) {
        const t = this.controls.target;
        if (this.spatialMode) {
            const quat = q ?? this.perspective.quaternion;
            this.perspective.quaternion.copy(quat);
            this.perspective.position.copy(t).add(new THREE.Vector3(0, 0, 1).applyQuaternion(quat).multiplyScalar(this.distance));
            this.perspective.updateMatrixWorld();
        } else {
            this.orthographic.position.set(t.x, t.y, t.z + 10000);
            this.orthographic.quaternion.identity();
            this.orthographic.zoom = 100 / (this.distance * HALF);
            this.orthographic.updateProjectionMatrix();
            this.orthographic.updateMatrixWorld();
        }
    }
    private fly(to: Flight['to'], duration: number, done?: () => void) {
        const from = this.current();
        if (this.reduced() || duration <= 0) { this.flight = { start: 0, duration: 0, from, to, done }; this.update(Infinity); return; }
        this.flight = { start: performance.now(), duration, from, to, done };
        this.changed();
    }
    /** Advances any flight; returns true while the camera still needs frames. */
    update(now = performance.now()): boolean {
        const f = this.flight;
        if (f) {
            const p = f.duration ? Math.max(0, Math.min(1, (now - f.start) / f.duration)) : 1, t = ease(p);
            this.controls.target.lerpVectors(f.from.target, f.to.target, t);
            this.distance = Math.exp(THREE.MathUtils.lerp(Math.log(f.from.distance), Math.log(f.to.distance), t));
            this.apply(f.from.q.clone().slerp(f.to.q, t));
            if (p >= 1) { this.flight = null; f.done?.(); this.controls.update(); this.changed(); }
            return p < 1;
        }
        return this.controls.update();
    }
    setSpatial(spatial: boolean) {
        if (spatial === this.spatialMode) return;
        this.capture();
        if (spatial) {
            // Begin exactly where the map is, then tilt into orbit.
            this.configure(true); this.apply(this.topDown());
            this.fly({ target: this.controls.target.clone(), q: this.tilted(), distance: this.distance }, 650);
        } else {
            this.fly({ target: this.controls.target.clone(), q: this.topDown(), distance: this.distance }, 520, () => { this.configure(false); this.apply(); this.changed(); });
        }
    }
    /** Fits a sphere into the view. `offsetPx` reserves that many CSS pixels on the right (an open dashboard). */
    focus(centre: Vec, radius: number, animate = true, offsetPx = 0) {
        const avail = Math.max(.3, (this.width - offsetPx) / this.width);
        const fit = Math.max(radius, 6) * 1.12 / HALF / Math.min(1, this.aspect * avail);
        const q = this.current().q, ppu = this.height / (2 * HALF * fit);
        const target = new THREE.Vector3(...centre).add(new THREE.Vector3(1, 0, 0).applyQuaternion(q).multiplyScalar(offsetPx / 2 / ppu));
        this.fly({ target, q, distance: fit }, animate ? 700 : 0);
    }
    state(): CameraState { this.capture(); const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(this.current().q); return { spatial: this.spatialMode, target: this.controls.target.toArray() as Vec, distance: this.distance, direction: dir.toArray() as Vec }; }
    restore(s: CameraState, animate = true) {
        const dir = new THREE.Vector3(...s.direction).normalize();
        if (s.spatial !== this.spatialMode) { if (s.spatial) { this.configure(true); this.apply(this.topDown()); } }
        const to = { target: new THREE.Vector3(...s.target), q: s.spatial ? this.tilted(dir) : this.topDown(), distance: s.distance };
        this.fly(to, animate ? 650 : 0, () => { if (!s.spatial && this.spatialMode) { this.configure(false); this.apply(); this.changed(); } });
    }
    zoom(factor: number) { this.capture(); this.fly({ ...this.current(), distance: THREE.MathUtils.clamp(this.distance / factor, 8, 40000) }, 200); }
    pan(x: number, y: number) {
        const q = this.current().q, d = this.distance * HALF * 2;
        const delta = new THREE.Vector3(x * d * this.aspect, y * d, 0).applyQuaternion(q);
        this.fly({ ...this.current(), target: this.controls.target.clone().add(delta) }, 160);
    }
    dispose() { this.flight = null; this.controls.removeEventListener('change', this.onChange); this.controls.removeEventListener('start', this.cancel); this.controls.dispose(); }
}
