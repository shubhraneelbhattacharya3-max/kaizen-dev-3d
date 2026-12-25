// KAIZEN's 3D reactor. It only draws; all state comes from the Python side.
import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { EffectComposer, Bloom } from "@react-three/postprocessing";
import * as THREE from "three";

type Live = { mode: string; level: number; speaking: boolean };
declare global { interface Window { kzLive: Live; kzLight: boolean; kzSetLight: (on: boolean) => void } }

const LOOK: Record<string, { color: string; speed: number; energy: number }> = {
  ASLEEP:    { color: "#1d5f99", speed: 0.25, energy: 0.35 },
  IDLE:      { color: "#22d3ff", speed: 0.6,  energy: 0.7 },
  LISTENING: { color: "#7ff6ff", speed: 1.0,  energy: 1.15 },
  THINKING:  { color: "#9b7bff", speed: 2.8,  energy: 1.0 },
  SEARCHING: { color: "#4f9dff", speed: 2.0,  energy: 1.05 },
  EXECUTING: { color: "#35ffd0", speed: 3.6,  energy: 1.35 },
  SPEAKING:  { color: "#5fe4ff", speed: 1.1,  energy: 1.1 },
  ERROR:     { color: "#ff3b55", speed: 0.5,  energy: 1.0 },
};

export function lookFor(live: Live) {
  if (live.mode === "ERROR") return "ERROR";
  if (live.speaking) return "SPEAKING";
  return LOOK[live.mode] ? live.mode : "IDLE";
}

// values shared by every part and eased each frame
const now = { color: new THREE.Color("#22d3ff"), speed: 0.6, energy: 0.7, pulse: 0, spin: 0, t: 0, name: "IDLE" };
const target = new THREE.Color();

function Driver() {
  useFrame((_, dt) => {
    const step = Math.min(dt, 0.1), k = 1 - Math.exp(-step * 5);
    const live = window.kzLive;
    now.name = lookFor(live);
    const look = LOOK[now.name];
    now.color.lerp(target.set(look.color), k);
    now.speed += (look.speed - now.speed) * k;
    now.energy += (look.energy - now.energy) * k;
    now.t += step;
    now.spin += step * now.speed;
    // the mic level is real; the speaking pulse is animation, not the audio itself
    const voice = now.name === "SPEAKING"
      ? 0.35 + 0.3 * Math.abs(Math.sin(now.t * 9) * Math.sin(now.t * 3.7))
      : now.name === "LISTENING" ? live.level : 0;
    now.pulse += (voice - now.pulse) * (1 - Math.exp(-step * 14));
  }, -1);
  return null;
}

// recolour any material to the current state colour
function useTint<T extends THREE.Material & { color: THREE.Color }>(mix = 0) {
  const ref = useRef<T>(null);
  useFrame(() => { ref.current?.color.copy(now.color).lerp(new THREE.Color("#ffffff"), mix); });
  return ref;
}

function Glow() {
  const texture = useMemo(() => {
    const c = document.createElement("canvas"); c.width = c.height = 256;
    const g = c.getContext("2d")!;
    const r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    r.addColorStop(0, "rgba(255,255,255,0.9)"); r.addColorStop(0.25, "rgba(255,255,255,0.28)");
    r.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = r; g.fillRect(0, 0, 256, 256);
    return new THREE.CanvasTexture(c);
  }, []);
  const sprite = useRef<THREE.Sprite>(null), mat = useTint<THREE.SpriteMaterial>();
  useFrame(() => {
    const s = 3.6 * (0.8 + now.energy * 0.3 + now.pulse * 0.7);
    sprite.current!.scale.set(s, s, 1);
    mat.current!.opacity = 0.28 + now.energy * 0.22;
  });
  return (<sprite ref={sprite}><spriteMaterial ref={mat} map={texture} transparent depthWrite={false} blending={THREE.AdditiveBlending} /></sprite>);
}

function Core() {
  const heart = useRef<THREE.Mesh>(null), shell = useRef<THREE.Mesh>(null), cage = useRef<THREE.Mesh>(null);
  const light = useRef<THREE.PointLight>(null), skin = useRef<THREE.MeshStandardMaterial>(null);
  const shellMat = useTint<THREE.MeshBasicMaterial>(), cageMat = useTint<THREE.MeshBasicMaterial>(0.4);
  useFrame(() => {
    const beat = 1 + Math.sin(now.t * 1.8) * 0.03 + now.pulse * 0.5;
    heart.current!.scale.setScalar(beat);
    shell.current!.rotation.set(now.spin * 0.3, now.spin * 0.5, 0);
    shell.current!.scale.setScalar(1 + now.pulse * 0.25);
    cage.current!.rotation.set(-now.spin * 0.45, now.spin * 0.2, now.spin * 0.15);
    skin.current!.emissive.copy(now.color);
    skin.current!.emissiveIntensity = 0.3 + now.energy * 0.35 + now.pulse * 0.9;
    light.current!.color.copy(now.color);
    light.current!.intensity = 8 + now.energy * 14 + now.pulse * 30;
  });
  return (
    <group>
      <pointLight ref={light} distance={14} />
      <mesh ref={heart}><icosahedronGeometry args={[0.46, 3]} /><meshStandardMaterial ref={skin} color="#06202e" roughness={0.3} metalness={0.4} flatShading /></mesh>
      <mesh ref={shell}><icosahedronGeometry args={[0.72, 1]} /><meshBasicMaterial ref={shellMat} wireframe transparent opacity={0.55} /></mesh>
      <mesh ref={cage}><dodecahedronGeometry args={[0.95, 0]} /><meshBasicMaterial ref={cageMat} wireframe transparent opacity={0.16} /></mesh>
    </group>
  );
}

type RingProps = { r: number; tube: number; arcs: number; fill: number; tilt: [number, number, number]; spin: number; glow?: boolean; wobble?: number };

function Ring({ r, tube, arcs, fill, tilt, spin, glow, wobble = 0 }: RingProps) {
  const outer = useRef<THREE.Group>(null), inner = useRef<THREE.Group>(null);
  const flat = useRef<THREE.MeshBasicMaterial>(null), metal = useRef<THREE.MeshStandardMaterial>(null);
  useFrame(() => {
    inner.current!.rotation.z = now.spin * spin;
    outer.current!.rotation.x = tilt[0] + Math.sin(now.t * 0.4 + r) * wobble;
    outer.current!.rotation.y = tilt[1] + Math.cos(now.t * 0.33 + r) * wobble;
    flat.current?.color.copy(now.color);
    if (metal.current) { metal.current.emissive.copy(now.color); metal.current.emissiveIntensity = 0.18 + now.energy * 0.22; }
  });
  const sweep = (Math.PI * 2 / arcs) * fill;
  return (
    <group ref={outer} rotation={tilt}>
      <group ref={inner}>
        {Array.from({ length: arcs }, (_, i) => (
          <mesh key={i} rotation={[0, 0, (i * Math.PI * 2) / arcs]}>
            <torusGeometry args={[r, tube, 12, Math.max(12, Math.round(96 * fill / arcs)), sweep]} />
            {glow ? <meshBasicMaterial ref={i === 0 ? flat : undefined} color="#22d3ff" transparent opacity={0.9} />
                  : <meshStandardMaterial ref={i === 0 ? metal : undefined} color="#5b86a6" metalness={0.85} roughness={0.28} />}
          </mesh>
        ))}
      </group>
    </group>
  );
}

// glow arcs share one material colour, so tint them all
function GlowRing(props: RingProps) {
  const group = useRef<THREE.Group>(null);
  useFrame(() => group.current!.traverse(o => {
    const m = (o as THREE.Mesh).material as THREE.MeshBasicMaterial | undefined;
    m?.color.copy(now.color);
  }));
  return <group ref={group}><Ring {...props} glow /></group>;
}

function Ticks({ r, count }: { r: number; count: number }) {
  const mesh = useRef<THREE.InstancedMesh>(null), mat = useTint<THREE.MeshBasicMaterial>();
  useEffect(() => {
    const o = new THREE.Object3D();
    for (let i = 0; i < count; i++) {
      const a = (i / count) * Math.PI * 2;
      o.position.set(Math.cos(a) * r, Math.sin(a) * r, 0); o.rotation.z = a;
      o.scale.set(i % 6 === 0 ? 2.4 : 1, 1, 1); o.updateMatrix();
      mesh.current!.setMatrixAt(i, o.matrix);
    }
    mesh.current!.instanceMatrix.needsUpdate = true;
  }, [r, count]);
  useFrame(() => { mesh.current!.rotation.z = -now.spin * 0.12; });
  return (<instancedMesh ref={mesh} args={[undefined, undefined, count]}><boxGeometry args={[0.07, 0.018, 0.02]} /><meshBasicMaterial ref={mat} transparent opacity={0.7} /></instancedMesh>);
}

function Wave({ r }: { r: number }) {
  const N = 180;
  const line = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    return new THREE.LineLoop(g, new THREE.LineBasicMaterial({ transparent: true, opacity: 0.85 }));
  }, []);
  useFrame(() => {
    const p = line.geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2;
      const d = r + (Math.sin(a * 12 + now.t * 9) * Math.sin(a * 5 - now.t * 6)) * now.pulse * 0.42;
      p.setXYZ(i, Math.cos(a) * d, Math.sin(a) * d, 0);
    }
    p.needsUpdate = true;
    (line.material as THREE.LineBasicMaterial).color.copy(now.color);
  });
  return <primitive object={line} />;
}

// drifting dust; while researching it streams into the core like incoming data
function Particles({ count }: { count: number }) {
  const points = useRef<THREE.Points>(null), mat = useTint<THREE.PointsMaterial>(0.3);
  const seed = useMemo(() => Array.from({ length: count }, () => ({
    a: Math.random() * Math.PI * 2, b: Math.acos(Math.random() * 2 - 1), r: 1.2 + Math.random() * 3.4, v: 0.3 + Math.random(),
  })), [count]);
  const buffer = useMemo(() => new Float32Array(count * 3), [count]);
  const flow = useRef(0);
  useFrame((_, dt) => {
    const inward = now.name === "SEARCHING";
    if (inward) flow.current += Math.min(dt, 0.1);
    seed.forEach((s, i) => {
      const r = inward ? 1 + ((((s.r - flow.current * s.v * 1.6) % 3.6) + 3.6) % 3.6) : s.r;
      const a = s.a + now.spin * 0.08 * s.v;
      buffer[i * 3] = Math.sin(s.b) * Math.cos(a) * r;
      buffer[i * 3 + 1] = Math.cos(s.b) * r;
      buffer[i * 3 + 2] = Math.sin(s.b) * Math.sin(a) * r;
    });
    points.current!.geometry.attributes.position.needsUpdate = true;
    mat.current!.size = inward ? 0.045 : 0.026;
  });
  return (
    <points ref={points} key={count}>
      <bufferGeometry><bufferAttribute attach="attributes-position" args={[buffer, 3]} /></bufferGeometry>
      <pointsMaterial ref={mat} size={0.026} transparent opacity={0.75} depthWrite={false} blending={THREE.AdditiveBlending} />
    </points>
  );
}

function Rig({ children }: { children: React.ReactNode }) {
  const group = useRef<THREE.Group>(null);
  const { viewport } = useThree();
  useFrame(({ pointer }) => {
    const g = group.current!;
    g.rotation.y += (pointer.x * 0.28 - g.rotation.y) * 0.04;
    g.rotation.x += (-pointer.y * 0.18 - g.rotation.x) * 0.04;
    const fit = Math.min(1, viewport.width / 11, viewport.height / 6.2);
    g.scale.setScalar(fit * (1 + now.pulse * 0.04));
    g.position.x = now.name === "ERROR" ? Math.sin(now.t * 40) * 0.02 : 0;
  });
  return <group ref={group} position={[0, 0.12, 0]}>{children}</group>;
}

// light mode draws 30 frames a second instead of every screen refresh
function Limiter({ on }: { on: boolean }) {
  const invalidate = useThree(s => s.invalidate);
  useEffect(() => {
    if (!on) return;
    const id = setInterval(() => invalidate(), 33);
    return () => clearInterval(id);
  }, [on, invalidate]);
  return null;
}

function Scene() {
  const [light, setLight] = useState(window.kzLight);
  window.kzSetLight = setLight;
  return (
    <Canvas camera={{ position: [0, 0, 7.2], fov: 45 }} dpr={light ? 1 : [1, 1.75]} frameloop={light ? "demand" : "always"}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }} eventSource={document.body} eventPrefix="client">
      <Limiter on={light} />
      <Driver />
      <ambientLight intensity={0.35} />
      <directionalLight position={[4, 5, 6]} intensity={1.6} color="#cfefff" />
      <directionalLight position={[-5, -2, 2]} intensity={0.8} color="#8a5cff" />
      <Rig>
        <Glow />
        <Core />
        <GlowRing r={1.22} tube={0.012} arcs={3} fill={0.72} tilt={[1.15, 0.2, 0]} spin={0.9} wobble={0.12} />
        <GlowRing r={1.42} tube={0.008} arcs={2} fill={0.85} tilt={[-0.9, 0.55, 0]} spin={-1.2} wobble={0.1} />
        <Ring r={1.68} tube={0.055} arcs={4} fill={0.68} tilt={[0.35, -0.25, 0]} spin={0.35} wobble={0.08} />
        <GlowRing r={1.83} tube={0.006} arcs={1} fill={0.8} tilt={[0.35, -0.25, 0]} spin={-0.7} />
        <Ring r={2.16} tube={0.038} arcs={3} fill={0.55} tilt={[-0.3, 0.3, 0]} spin={-0.25} wobble={0.06} />
        <Wave r={2.34} />
        <Ticks r={2.55} count={96} />
        <GlowRing r={2.76} tube={0.007} arcs={2} fill={0.34} tilt={[0, 0, 0]} spin={0.18} />
        <Particles count={light ? 220 : 900} />
      </Rig>
      {!light && (<EffectComposer><Bloom mipmapBlur intensity={0.8} luminanceThreshold={0.18} luminanceSmoothing={0.3} /></EffectComposer>)}
    </Canvas>
  );
}

class Safe extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { document.body.classList.add("no3d"); }
  render() { return this.state.failed ? null : this.props.children; }
}

createRoot(document.getElementById("reactor")!).render(<Safe><Scene /></Safe>);
