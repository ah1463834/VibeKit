import React from "react";
import {
  AbsoluteFill,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { TextCase, VibeProps } from "./VibeVideo";

/**
 * Isometric explainer renderer.
 *
 * The reference language is flat-shaded 3D objects on a pale paper stage,
 * a slow drifting camera and heavy black sentence-case type. Everything here
 * is drawn as SVG polygons with a fixed isometric projection so it renders
 * identically in Chromium on every platform.
 */

type P = { x: number; y: number };
type Project = (x: number, y: number, z: number) => P;

const ISO_X = Math.cos(Math.PI / 6);
const ISO_Y = Math.sin(Math.PI / 6);
const LIME = "#c9f24d";
const CORAL = "#e8615a";

function makeProject(unit: number, ox: number, oy: number): Project {
  return (x, y, z) => ({
    x: ox + (x - y) * ISO_X * unit,
    y: oy + (x + y) * ISO_Y * unit - z * unit,
  });
}

function poly(points: P[]): string {
  return points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
}

function shade(hex: string, amount: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return hex;
  const num = parseInt(clean, 16);
  let r = (num >> 16) & 255;
  let g = (num >> 8) & 255;
  let b = num & 255;
  if (amount >= 0) {
    r = Math.round(r + (255 - r) * amount);
    g = Math.round(g + (255 - g) * amount);
    b = Math.round(b + (255 - b) * amount);
  } else {
    r = Math.round(r * (1 + amount));
    g = Math.round(g * (1 + amount));
    b = Math.round(b * (1 + amount));
  }
  const to = (v: number) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, "0");
  return `#${to(r)}${to(g)}${to(b)}`;
}

function formatText(text: string, mode: TextCase): string {
  if (mode === "upper") return text.toUpperCase();
  if (mode === "title") {
    return text.replace(/\w\S*/g, (word) => {
      if (/[A-Z]/.test(word.slice(1)) || /\d/.test(word)) return word;
      return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
    });
  }
  return text;
}

/* ------------------------------------------------------------------ */
/* primitives                                                          */
/* ------------------------------------------------------------------ */

const Cube: React.FC<{
  p: Project;
  x: number;
  y: number;
  z?: number;
  w: number;
  d: number;
  h: number;
  color: string;
  opacity?: number;
  stroke?: string;
}> = ({ p, x, y, z = 0, w, d, h, color, opacity = 1, stroke }) => {
  const top = [
    p(x, y, z + h),
    p(x + w, y, z + h),
    p(x + w, y + d, z + h),
    p(x, y + d, z + h),
  ];
  const south = [
    p(x, y + d, z + h),
    p(x + w, y + d, z + h),
    p(x + w, y + d, z),
    p(x, y + d, z),
  ];
  const east = [
    p(x + w, y, z + h),
    p(x + w, y + d, z + h),
    p(x + w, y + d, z),
    p(x + w, y, z),
  ];
  return (
    <g opacity={opacity} stroke={stroke} strokeWidth={stroke ? 1.5 : 0}>
      <polygon points={poly(top)} fill={shade(color, 0.1)} />
      <polygon points={poly(south)} fill={shade(color, -0.14)} />
      <polygon points={poly(east)} fill={shade(color, -0.3)} />
    </g>
  );
};

const GridTop: React.FC<{
  p: Project;
  x: number;
  y: number;
  z: number;
  w: number;
  d: number;
  cells: number;
  color: string;
}> = ({ p, x, y, z, w, d, cells, color }) => (
  <g stroke={color} strokeWidth={1.2} opacity={0.55}>
    {Array.from({ length: cells + 1 }).map((_, i) => {
      const t = i / cells;
      return (
        <line
          key={`v${i}`}
          x1={p(x + w * t, y, z).x}
          y1={p(x + w * t, y, z).y}
          x2={p(x + w * t, y + d, z).x}
          y2={p(x + w * t, y + d, z).y}
        />
      );
    })}
    {Array.from({ length: cells + 1 }).map((_, i) => {
      const t = i / cells;
      return (
        <line
          key={`h${i}`}
          x1={p(x, y + d * t, z).x}
          y1={p(x, y + d * t, z).y}
          x2={p(x + w, y + d * t, z).x}
          y2={p(x + w, y + d * t, z).y}
        />
      );
    })}
  </g>
);

const PlaneText: React.FC<{
  p: Project;
  x: number;
  y: number;
  z: number;
  text: string;
  size: number;
  color: string;
  unit: number;
}> = ({ p, x, y, z, text, size, color, unit }) => {
  const origin = p(x, y, z);
  const a = ISO_X * unit;
  const b = ISO_Y * unit;
  const c = -ISO_X * unit;
  const d = ISO_Y * unit;
  return (
    <text
      transform={`matrix(${a},${b},${c},${d},${origin.x},${origin.y})`}
      fontFamily="Inter, sans-serif"
      fontWeight={800}
      fontSize={size}
      fill={color}
      letterSpacing="0.02em"
    >
      {text.toUpperCase()}
    </text>
  );
};

const Sphere: React.FC<{
  p: Project;
  x: number;
  y: number;
  z: number;
  r: number;
  color: string;
}> = ({ p, x, y, z, r, color }) => {
  const c = p(x, y, z);
  return (
    <g>
      <ellipse cx={c.x} cy={c.y + r * 1.15} rx={r * 0.9} ry={r * 0.32} fill="rgba(20,30,25,0.12)" />
      <circle cx={c.x} cy={c.y} r={r} fill={color} />
      <circle cx={c.x - r * 0.32} cy={c.y - r * 0.38} r={r * 0.34} fill="rgba(255,255,255,0.5)" />
    </g>
  );
};

/* ------------------------------------------------------------------ */
/* scenes                                                              */
/* ------------------------------------------------------------------ */

type SceneProps = {
  p: Project;
  palette: string[];
  frame: number;
  unit: number;
};

const Platform: React.FC<SceneProps & { w?: number; d?: number; color: string }> = ({
  p,
  w = 36,
  d = 36,
  color,
}) => (
  <Cube p={p} x={-w / 2} y={-d / 2} z={-1.1} w={w} d={d} h={1.1} color={color} />
);

const ChipScene: React.FC<SceneProps> = ({ p, palette, frame, unit }) => {
  const [, cool, warm, accent, ink, white] = palette;
  const ring = 14;
  return (
    <g>
      <Platform p={p} color={shade(cool, -0.04)} />
      <Cube p={p} x={-8} y={-8} z={0} w={16} d={16} h={0.35} color={shade(white, -0.04)} />
      <Cube p={p} x={-5.4} y={-5.4} z={0.35} w={10.8} d={10.8} h={0.5} color={shade(accent, 0.05)} />
      <Cube p={p} x={-3.2} y={-3.2} z={0.85} w={6.4} d={6.4} h={0.55} color={shade(white, -0.02)} />
      <GridTop p={p} x={-3.2} y={-3.2} z={1.41} w={6.4} d={6.4} cells={5} color={shade(ink, 0.55)} />
      {Array.from({ length: ring }).map((_, i) => {
        const angle = (i / ring) * Math.PI * 2;
        return (
          <Cube
            key={`ring-${i}`}
            p={p}
            x={Math.cos(angle) * 5.2 - 0.45}
            y={Math.sin(angle) * 5.2 - 0.45}
            z={0.35}
            w={0.9}
            d={0.9}
            h={0.55}
            color={warm}
          />
        );
      })}
      {[
        [-7.2, -6.6],
        [5.4, -6.8],
        [-7.4, 5.2],
        [5.2, 5.4],
      ].map(([x, y], i) => (
        <Cube key={`chip-${i}`} p={p} x={x} y={y} z={0} w={3.1} d={2.1} h={0.45} color={shade(ink, 0.12)} />
      ))}
      {Array.from({ length: 13 }).map((_, i) => {
        const seed = i * 1.7;
        const x = Math.sin(seed) * 3.4;
        const y = Math.cos(seed * 1.3) * 3.4;
        const z = 1.9 + Math.abs(Math.sin(frame / 14 + i)) * 1.7;
        const r = unit * (0.24 + (i % 3) * 0.05);
        return <Sphere key={`s-${i}`} p={p} x={x} y={y} z={z} r={r} color={LIME} />;
      })}
      <Sphere p={p} x={-4.6} y={2.4} z={1.3} r={unit * 0.2} color={LIME} />
      <Sphere p={p} x={4.4} y={-2.2} z={1.6} r={unit * 0.18} color={LIME} />
    </g>
  );
};

const BlocksScene: React.FC<SceneProps> = ({ p, palette, frame, unit }) => {
  const [, cool, warm, accent, ink, white] = palette;
  const blockColors = [cool, warm, accent, CORAL, LIME, shade(cool, -0.2)];
  const labels = ["GPU", "MEM", "AI", "IMAGE", "DATA", "CHIP"];
  return (
    <g>
      <Platform p={p} w={26} d={22} color={shade(cool, 0.02)} />
      <Cube p={p} x={-11} y={-7.5} z={0} w={22} d={15} h={0.3} color={shade(white, -0.05)} />
      {blockColors.map((color, i) => {
        const col = i % 3;
        const row = Math.floor(i / 3);
        const x = -7.2 + col * 4.8;
        const y = -4.8 + row * 4.2;
        const h = 1.5 + (i % 2) * 0.5;
        return (
          <g key={`block-${i}`}>
            <Cube p={p} x={x} y={y} z={0.3} w={3.8} d={3.0} h={h} color={color} />
            <Cube
              p={p}
              x={x + 0.3}
              y={y + 0.25}
              z={0.3 + h}
              w={3.2}
              d={0.5}
              h={0.08}
              color={shade(color, 0.25)}
            />
            <PlaneText
              p={p}
              x={x + 0.38}
              y={y + 1.05}
              z={0.3 + h + 0.04}
              text={labels[i]}
              size={labels[i].length > 4 ? 0.62 : 0.82}
              color={i === 2 || i === 3 || i === 5 ? "#f7fff0" : shade(ink, 0.12)}
              unit={unit}
            />
          </g>
        );
      })}
      <Cube p={p} x={-5.5} y={6.6} z={0.3} w={11} d={0.35} h={0.12} color={shade(warm, -0.15)} />
      <Cube p={p} x={-5.5} y={7.1} z={0.3} w={11} d={0.35} h={0.12} color={shade(warm, -0.15)} />
      <Cube p={p} x={-1.4} y={5.8} z={0.3} w={3.0} d={2.0} h={1.1} color={CORAL} />
      <Cube p={p} x={-1.4} y={5.8} z={1.4} w={3.0} d={2.0} h={0.32} color={shade("#2a2a2e", 0.1)} />
      {[-1.3, 1.2].map((dx, i) => (
        <circle
          key={`wheel-${i}`}
          cx={p(dx, 5.75, 0.3).x}
          cy={p(dx, 5.75, 0.3).y}
          r={unit * 0.3}
          fill="#232327"
        />
      ))}
      <Cube p={p} x={6.6} y={3.8} z={0.3} w={1.4} d={1.4} h={1.9} color={shade(white, -0.02)} />
      <circle
        cx={p(8.0, 4.5, 1.25).x}
        cy={p(8.0, 4.5, 1.25).y}
        r={unit * 0.4}
        fill="none"
        stroke={shade(white, -0.1)}
        strokeWidth={unit * 0.16}
      />
      {Array.from({ length: 5 }).map((_, i) => (
        <Sphere
          key={`b-${i}`}
          p={p}
          x={-2.5 + i * 1.2}
          y={-6.6}
          z={1.4 + Math.abs(Math.sin(frame / 16 + i)) * 0.8}
          r={unit * 0.2}
          color={LIME}
        />
      ))}
    </g>
  );
};

const MachineScene: React.FC<SceneProps> = ({ p, palette, frame, unit }) => {
  const [, cool, warm, accent, ink, white] = palette;
  const boxes = [
    { x: -10, w: 5.4, h: 4.6 },
    { x: -4.2, w: 7.4, h: 5.4 },
    { x: 3.6, w: 6.2, h: 4.2 },
  ];
  return (
    <g>
      <Platform p={p} color={shade(cool, 0.06)} />
      <Cube p={p} x={-13} y={-13} z={0} w={26} d={26} h={0.12} color={shade(white, -0.08)} />
      <GridTop p={p} x={-13} y={-13} z={0.13} w={26} d={26} cells={13} color={shade(ink, 0.6)} />
      <Cube p={p} x={-13} y={-11.5} z={0} w={26} d={0.35} h={0.06} color={shade(warm, 0.1)} />
      <Cube p={p} x={-13} y={8.5} z={0} w={26} d={0.35} h={0.06} color={shade(warm, 0.1)} />
      <Cube p={p} x={-13} y={-12} z={0} w={1} d={24} h={5.4} color={shade(white, -0.06)} />
      {boxes.map((box, i) => (
        <g key={`machine-${i}`}>
          <Cube p={p} x={box.x} y={-3.4} z={0.12} w={box.w} d={5.2} h={box.h} color={shade(white, -0.02)} />
          <Cube
            p={p}
            x={box.x + 0.3}
            y={-3.1}
            z={0.12 + box.h * 0.55}
            w={box.w - 0.6}
            d={0.12}
            h={0.28}
            color={shade(cool, -0.12)}
          />
          <Cube
            p={p}
            x={box.x + box.w * 0.55}
            y={-3.3}
            z={0.12 + box.h * 0.7}
            w={0.9}
            d={0.12}
            h={0.9}
            color={shade(ink, 0.35)}
          />
        </g>
      ))}
      <Cube p={p} x={-11} y={-6.2} z={0.12} w={2.2} d={1.6} h={1.5} color={shade(white, -0.1)} />
      <Cube p={p} x={-8.4} y={-6.2} z={0.12} w={2.2} d={1.6} h={1.5} color={shade(white, -0.1)} />
      <Cube p={p} x={-12.6} y={-3.2} z={0.12} w={25.2} d={0.5} h={0.3} color={shade(ink, 0.5)} />
      <Cube p={p} x={-12.6} y={-3.2} z={5.6} w={25.2} d={0.5} h={0.3} color={shade(ink, 0.4)} />
      {[-10, 0, 10].map((x, i) => (
        <Cube key={`post-${i}`} p={p} x={x} y={-3.2} z={0.12} w={0.35} d={0.5} h={5.5} color={shade(ink, 0.5)} />
      ))}
      {Array.from({ length: 6 }).map((_, i) => (
        <Sphere
          key={`m-${i}`}
          p={p}
          x={-6 + i * 2.2}
          y={5.4}
          z={0.9 + Math.abs(Math.sin(frame / 18 + i * 0.8)) * 0.9}
          r={unit * 0.2}
          color={LIME}
        />
      ))}
      <Cube p={p} x={7} y={6.4} z={0.12} w={3.2} d={2.4} h={0.9} color={CORAL} />
      <Cube p={p} x={7} y={6.4} z={1.02} w={3.2} d={2.4} h={0.18} color={shade("#2a2a2e", 0.1)} />
    </g>
  );
};

/* ------------------------------------------------------------------ */
/* text + scene wrapper                                                */
/* ------------------------------------------------------------------ */

const Kicker: React.FC<{ palette: string[]; text: string; bodyFont: string; width: number }> = ({
  palette,
  text,
  bodyFont,
  width,
}) => (
  <div
    style={{
      display: "flex",
      alignItems: "center",
      gap: width * 0.018,
      marginBottom: width * 0.028,
    }}
  >
    <div style={{ width: width * 0.05, height: Math.max(4, width * 0.006), borderRadius: 99, background: palette[3] }} />
    <span
      style={{
        fontFamily: `'${bodyFont}', sans-serif`,
        fontSize: width * 0.019,
        letterSpacing: "0.24em",
        textTransform: "uppercase",
        color: shade(palette[4], 0.25),
        fontWeight: 600,
      }}
    >
      {text}
    </span>
  </div>
);

const IsoScene: React.FC<
  SceneProps & {
    text: string;
    variant: number;
    isLast: boolean;
    displayFont: string;
    bodyFont: string;
    textCase: TextCase;
    width: number;
    height: number;
    durationInFrames: number;
    index: number;
    total: number;
  }
> = ({
  p,
  palette,
  frame,
  unit,
  text,
  variant,
  isLast,
  displayFont,
  bodyFont,
  textCase,
  width,
  height,
  durationInFrames,
  index,
  total,
}) => {
  const [, , , accent, ink] = palette;
  const local = frame;
  const fadeIn = interpolate(local, [0, 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = isLast
    ? 1
    : interpolate(local, [durationInFrames - 10, durationInFrames], [1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
  const opacity = Math.min(fadeIn, fadeOut);

  const headline = formatText(text, textCase);
  const fontSize =
    width *
    (headline.length > 42
      ? 0.062
      : headline.length > 30
        ? 0.072
        : headline.length > 20
          ? 0.082
          : 0.09);
  const scene = variant % 3;

  return (
    <AbsoluteFill style={{ opacity }}>
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`}>
        <g>
          {scene === 0 ? <ChipScene p={p} palette={palette} frame={frame} unit={unit} /> : null}
          {scene === 1 ? <BlocksScene p={p} palette={palette} frame={frame} unit={unit} /> : null}
          {scene === 2 ? <MachineScene p={p} palette={palette} frame={frame} unit={unit} /> : null}
        </g>
      </svg>

      <div
        style={{
          position: "absolute",
          top: height * 0.075,
          left: width * 0.075,
          right: width * 0.075,
          color: ink,
          transform: `translateY(${(1 - fadeIn) * 16}px)`,
        }}
      >
        <Kicker palette={palette} text={`VIBEKIT / ${String(index + 1).padStart(2, "0")}`} bodyFont={bodyFont} width={width} />
        <h1
          style={{
            fontFamily: `'${displayFont}', sans-serif`,
            fontWeight: 900,
            fontSize,
            lineHeight: 1.04,
            letterSpacing: "-0.035em",
            margin: 0,
            maxWidth: "100%",
            overflowWrap: "break-word",
          }}
        >
          {headline}
        </h1>
        {isLast ? (
          <div style={{ marginTop: height * 0.03, display: "flex", alignItems: "center", gap: width * 0.02 }}>
            <div
              style={{
                padding: `${height * 0.013}px ${width * 0.045}px`,
                borderRadius: 999,
                background: accent,
                color: "#f9ffef",
                fontFamily: `'${bodyFont}', sans-serif`,
                fontWeight: 800,
                fontSize: width * 0.026,
                letterSpacing: "0.02em",
              }}
            >
              SAVE THIS POST
            </div>
            <span
              style={{
                fontFamily: `'${bodyFont}', sans-serif`,
                fontSize: width * 0.018,
                letterSpacing: "0.16em",
                textTransform: "uppercase",
                opacity: 0.55,
              }}
            >
              {String(total).padStart(2, "0")} beats
            </span>
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* root                                                               */
/* ------------------------------------------------------------------ */

export const IsoVideo: React.FC<VibeProps> = (props) => {
  const frame = useCurrentFrame();
  const config = useVideoConfig();
  const fps = props.fps || config.fps;
  const duration = props.durationInFrames || config.durationInFrames;
  const palette = props.palette.length >= 6 ? props.palette : [...props.palette, "#15171a", "#ffffff"];
  const paper = palette[0];
  const ink = palette[4];
  const unit = props.width / 26;
  const project = makeProject(unit, props.width / 2, props.height * 0.64);

  const lines = props.lines.length ? props.lines : [props.title];
  const total = lines.length;

  // Give the hook and CTA a little less time than the explanatory beats.
  const weights = lines.map((_, i) => (i === 0 ? 2.4 : i === lines.length - 1 ? 3.2 : 5.5));
  const weightSum = weights.reduce((a, b) => a + b, 0);
  const lengths = weights.map((w) => Math.max(1, Math.round((w / weightSum) * duration)));

  const cameraScale = interpolate(frame, [0, duration], [1.0, 1.055], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const cameraX = Math.sin(frame / (fps * 3.2)) * props.width * 0.006;
  const cameraY = Math.cos(frame / (fps * 4.1)) * props.width * 0.004;

  let cursor = 0;

  return (
    <AbsoluteFill style={{ background: paper }}>
      <AbsoluteFill
        style={{
          background: `linear-gradient(180deg, ${shade(paper, 0.4)} 0%, ${paper} 52%, ${shade(paper, -0.05)} 100%)`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(${shade(ink, 0.72)} 1.6px, transparent 1.7px)`,
          backgroundSize: `${Math.round(props.width / 34)}px ${Math.round(props.width / 34)}px`,
          opacity: 0.22,
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 50% 42%, transparent 42%, ${shade(ink, 0.82)}55 100%)`,
        }}
      />
      <AbsoluteFill style={{ transform: `scale(${cameraScale}) translate(${cameraX}px, ${cameraY}px)` }}>
        {lines.map((line, index) => {
          const from = cursor;
          const len = lengths[index];
          cursor += len;
          return (
            <Sequence key={`${line}-${index}`} from={from} durationInFrames={len}>
              <IsoScene
                p={project}
                palette={palette}
                frame={frame - from}
                unit={unit}
                text={line}
                variant={index}
                isLast={index === lines.length - 1}
                displayFont={props.displayFont}
                bodyFont={props.bodyFont}
                textCase={props.textCase}
                width={props.width}
                height={props.height}
                durationInFrames={len}
                index={index}
                total={total}
              />
            </Sequence>
          );
        })}
      </AbsoluteFill>
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: 0.05,
          mixBlendMode: "multiply",
          pointerEvents: "none",
          backgroundImage: `url(${staticFile("grain.png")})`,
          backgroundRepeat: "repeat",
          backgroundSize: "180px 180px",
        }}
      />
    </AbsoluteFill>
  );
};
