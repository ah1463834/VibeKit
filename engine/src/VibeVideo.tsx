import React from "react";
import {
  AbsoluteFill,
  interpolate,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { IsoVideo } from "./IsoVideo";

export type TextCase = "upper" | "title" | "sentence";

export type VibeProps = {
  title: string;
  lines: string[];
  style: string;
  palette: string[];
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  displayFont: string;
  bodyFont: string;
  textCase: TextCase;
  camera: string;
  transitions: string[];
  textAnimation: string;
  bpm?: number | null;
  source?: { aspect?: string; duration?: number };
};

export const defaultVibeProps: VibeProps = {
  title: "HOOK: ye video rukne wali nahi hai",
  lines: [
    "HOOK: ye video rukne wali nahi hai",
    "Build the moment, then break the pattern",
    "Save this / follow for part 2",
  ],
  style: "viral3d",
  palette: ["#8b5cf6", "#ec4899", "#22d3ee", "#f59e0b", "#0b0714", "#f4f0ff"],
  width: 1080,
  height: 1920,
  fps: 30,
  durationInFrames: 300,
  displayFont: "Anton",
  bodyFont: "Inter",
  textCase: "upper",
  camera: "fast_zoom_pan",
  transitions: ["whip_pan", "flash_zoom", "hard_cut"],
  textAnimation: "kinetic_pop",
  bpm: 128,
};

const clamp = {
  extrapolateLeft: "clamp" as const,
  extrapolateRight: "clamp" as const,
};

function withAlpha(hex: string, alpha: string) {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return hex;
  return `#${clean}${alpha}`;
}

function applyCase(text: string, mode: TextCase) {
  if (mode === "upper") return text.toUpperCase();
  if (mode === "title") {
    return text.replace(/\w\S*/g, (word) => {
      // keep acronyms, model numbers and mixed-case brand names intact
      if (/[A-Z]/.test(word.slice(1)) || /\d/.test(word)) return word;
      return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
    });
  }
  return text;
}

const FontFaces: React.FC = () => (
  <style>{`
    @font-face { font-family: 'Anton'; src: url(${staticFile("fonts/Anton-Regular.ttf")}) format('truetype'); font-weight: 400; }
    @font-face { font-family: 'Space Grotesk'; src: url(${staticFile("fonts/SpaceGrotesk.ttf")}) format('truetype'); font-weight: 300 700; }
    @font-face { font-family: 'Inter'; src: url(${staticFile("fonts/Inter.ttf")}) format('truetype'); font-weight: 100 900; }
  `}</style>
);

const Grain: React.FC = () => (
  <div
    style={{
      position: "absolute",
      inset: 0,
      opacity: 0.06,
      mixBlendMode: "overlay",
      pointerEvents: "none",
      backgroundImage: `url(${staticFile("grain.png")})`,
      backgroundRepeat: "repeat",
      backgroundSize: "160px 160px",
    }}
  />
);

const Background: React.FC<{
  frame: number;
  palette: string[];
  style: string;
  width: number;
  height: number;
}> = ({ frame, palette, style, width, height }) => {
  const c0 = palette[0] || "#8b5cf6";
  const c1 = palette[1] || "#ec4899";
  const c2 = palette[2] || "#22d3ee";
  const c3 = palette[3] || "#f59e0b";
  const dark = palette[4] || "#0b0714";
  const light = style === "minimal";
  const drift = Math.sin(frame / 48) * 70;
  const drift2 = Math.cos(frame / 62) * 90;

  return (
    <AbsoluteFill style={{ backgroundColor: light ? "#f4f1fb" : dark, overflow: "hidden" }}>
      <div
        style={{
          position: "absolute",
          width: width * 1.15,
          height: height * 0.85,
          left: -width * 0.25 + drift,
          top: -height * 0.18,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${withAlpha(c0, light ? "55" : "aa")}, transparent 62%)`,
          opacity: light ? 0.55 : 0.85,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: width * 0.95,
          height: height * 0.7,
          right: -width * 0.3 + drift2,
          bottom: -height * 0.12,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${withAlpha(c1, light ? "44" : "99")}, transparent 62%)`,
          opacity: 0.8,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: width * 0.7,
          height: width * 0.7,
          right: width * 0.05,
          top: height * 0.28,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${withAlpha(c2, "55")}, transparent 65%)`,
          opacity: style === "cinematic" ? 0.35 : 0.6,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: light ? 0.18 : 0.22,
          backgroundImage: `linear-gradient(${withAlpha(c3, "44")} 1px, transparent 1px), linear-gradient(90deg, ${withAlpha(c3, "44")} 1px, transparent 1px)`,
          backgroundSize: `${Math.round(width / 14)}px ${Math.round(width / 14)}px`,
          maskImage: "linear-gradient(to bottom, transparent, black 20%, black 80%, transparent)",
          WebkitMaskImage: "linear-gradient(to bottom, transparent, black 20%, black 80%, transparent)",
        }}
      />
      {(style === "viral3d" || style === "kinetic") && (
        <>
          <div
            style={{
              position: "absolute",
              left: -width * 0.18,
              top: height * 0.08,
              width: width * 0.55,
              height: width * 0.55,
              borderRadius: "50%",
              border: `${Math.max(2, width * 0.004)}px solid ${withAlpha(c1, "66")}`,
              transform: `rotate(${frame * 0.7}deg)`,
              opacity: 0.55,
            }}
          />
          <div
            style={{
              position: "absolute",
              right: -width * 0.12,
              bottom: height * 0.16,
              width: width * 0.34,
              height: width * 0.34,
              borderRadius: "50%",
              border: `${Math.max(2, width * 0.003)}px solid ${withAlpha(c2, "55")}`,
              transform: `rotate(${-frame * 1.1}deg)`,
              opacity: 0.45,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: "-30%",
              right: "-30%",
              bottom: 0,
              height: "48%",
              perspective: 700,
              overflow: "hidden",
              opacity: light ? 0.2 : 0.4,
            }}
          >
            <div
              style={{
                position: "absolute",
                inset: "-40% 0 0 0",
                backgroundImage: `linear-gradient(${withAlpha(c3, "77")} 1px, transparent 1px), linear-gradient(90deg, ${withAlpha(c3, "77")} 1px, transparent 1px)`,
                backgroundSize: `${Math.round(width / 12)}px ${Math.round(width / 12)}px`,
                transform: "rotateX(74deg)",
                transformOrigin: "bottom center",
                maskImage: "linear-gradient(to top, black, transparent 82%)",
                WebkitMaskImage: "linear-gradient(to top, black, transparent 82%)",
              }}
            />
          </div>
        </>
      )}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: light
            ? "radial-gradient(circle at 50% 40%, transparent 30%, rgba(20, 10, 40, 0.12))"
            : "radial-gradient(circle at 50% 45%, transparent 25%, rgba(0, 0, 0, 0.55))",
        }}
      />
      {style === "cinematic" || style === "documentary" ? (
        <>
          <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: height * 0.06, background: "#000" }} />
          <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: height * 0.06, background: "#000" }} />
        </>
      ) : null}
    </AbsoluteFill>
  );
};

const Flash: React.FC<{ frame: number; color: string }> = ({ frame, color }) => {
  const opacity = interpolate(frame, [0, 5, 14], [0.3, 0.1, 0], clamp);
  return <AbsoluteFill style={{ backgroundColor: color, opacity }} />;
};

const Hook: React.FC<{
  text: string;
  index: number;
  total: number;
  palette: string[];
  style: string;
  displayFont: string;
  bodyFont: string;
  textCase: TextCase;
  width: number;
  height: number;
  fps: number;
}> = ({ text, index, total, palette, style, displayFont, bodyFont, textCase, width, height, fps }) => {
  const frame = useCurrentFrame();
  const pop = spring({ frame, fps, config: { damping: 12, mass: 0.7, stiffness: 120 } });
  const rotateX = interpolate(frame, [0, 22], [26, 0], clamp);
  const translateY = interpolate(frame, [0, 22], [70, 0], clamp);
  const scale = interpolate(frame, [0, 10, 30], [1.14, 1.02, 1], clamp);
  const accent = palette[1] || palette[0] || "#ec4899";
  const editorial = style === "documentary" || style === "cinematic";
  const centered = style === "minimal";
  const fontSize = Math.max(
    width * 0.05,
    Math.min(
      width * (editorial ? 0.09 : 0.135),
      (width * (editorial ? 1.5 : 1.75)) / Math.max(10, text.length),
    ),
  );

  return (
    <AbsoluteFill
      style={{
        justifyContent: editorial ? "flex-end" : "center",
        alignItems: centered ? "center" : "flex-start",
        textAlign: centered ? "center" : "left",
        padding: width * 0.08,
        paddingBottom: editorial ? height * 0.16 : width * 0.08,
        perspective: 1200,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: height * 0.03, justifyContent: centered ? "center" : "flex-start" }}>
        <div style={{ width: 46, height: 6, borderRadius: 999, backgroundColor: accent }} />
        <span style={{ fontFamily: `'${bodyFont}', sans-serif`, fontSize: width * 0.022, letterSpacing: "0.24em", textTransform: "uppercase", opacity: 0.75 }}>
          VIBEKIT / {style}
        </span>
      </div>
      <h1
        style={{
          fontFamily: `'${displayFont}', sans-serif`,
          fontSize,
          lineHeight: 1.02,
          letterSpacing: style === "minimal" ? "-0.03em" : "0.01em",
          textTransform: textCase === "upper" ? "uppercase" : "none",
          opacity: pop,
          transform: `translateY(${translateY}px) rotateX(${rotateX}deg) scale(${scale})`,
          textShadow: style === "viral3d" || style === "kinetic" ? `0 24px 80px ${withAlpha(accent, "66")}` : "none",
          width: "100%",
          overflowWrap: "break-word",
          margin: 0,
        }}
      >
        {applyCase(text, textCase)}
      </h1>
      <div style={{ marginTop: height * 0.04, display: "flex", alignItems: "center", gap: 16, justifyContent: centered ? "center" : "flex-start", width: "100%" }}>
        <span style={{ fontFamily: `'${bodyFont}', sans-serif`, fontSize: width * 0.024, opacity: 0.6 }}>
          {String(index + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
        </span>
        <div style={{ height: 1, flex: 1, background: style === "minimal" ? "linear-gradient(90deg, rgba(22,15,42,0.25), transparent)" : "linear-gradient(90deg, rgba(255,255,255,0.32), transparent)" }} />
      </div>
      <Flash frame={frame} color={palette[5] || "#ffffff"} />
    </AbsoluteFill>
  );
};

const Line: React.FC<{
  text: string;
  index: number;
  total: number;
  palette: string[];
  style: string;
  displayFont: string;
  bodyFont: string;
  textCase: TextCase;
  width: number;
  height: number;
  fps: number;
}> = ({ text, index, total, palette, style, displayFont, bodyFont, textCase, width, height, fps }) => {
  const frame = useCurrentFrame();
  const words = applyCase(text, textCase).split(/\s+/).filter(Boolean);
  const accent = palette[(index + 1) % palette.length] || "#22d3ee";
  const alignRight = index % 2 === 1 && style !== "documentary";
  const fontSize = Math.max(width * 0.05, Math.min(width * 0.115, (width * 1.5) / Math.max(8, text.length)));
  const lineIn = spring({ frame, fps, config: { damping: 16, mass: 0.8, stiffness: 90 } });
  const ghostSize = width * 0.42;

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: alignRight ? "flex-end" : "flex-start",
        padding: width * 0.075,
        textAlign: alignRight ? "right" : "left",
        perspective: 1000,
      }}
    >
      <div
        style={{
          position: "absolute",
          right: alignRight ? width * 0.04 : undefined,
          left: alignRight ? undefined : width * 0.04,
          top: height * 0.22,
          fontFamily: `'${displayFont}', sans-serif`,
          fontSize: ghostSize,
          lineHeight: 1,
          color: withAlpha(accent, "16"),
          transform: "translateZ(-120px)",
          userSelect: "none",
        }}
      >
        {String(index + 1).padStart(2, "0")}
      </div>
      <div
        style={{
          position: "relative",
          maxWidth: "100%",
          opacity: lineIn,
          transform: `translateY(${(1 - lineIn) * 30}px)`,
        }}
      >
        <div
          style={{
            display: "inline-block",
            marginBottom: height * 0.018,
            padding: `${height * 0.006}px ${width * 0.018}px`,
            border: `1px solid ${withAlpha(accent, "66")}`,
            borderRadius: 999,
            fontFamily: `'${bodyFont}', sans-serif`,
            fontSize: width * 0.018,
            letterSpacing: "0.22em",
            textTransform: "uppercase",
            color: accent,
            background: withAlpha(accent, "12"),
          }}
        >
          BEAT {String(index + 1).padStart(2, "0")}
        </div>
        <div
          style={{
            fontFamily: `'${displayFont}', sans-serif`,
            fontSize,
            lineHeight: 1.06,
            letterSpacing: style === "minimal" ? "-0.03em" : "0.005em",
            textTransform: textCase === "upper" ? "uppercase" : "none",
            display: "flex",
            flexWrap: "wrap",
            gap: `0 ${fontSize * 0.26}px`,
            justifyContent: alignRight ? "flex-end" : "flex-start",
          }}
        >
          {words.map((word, wordIndex) => {
            const wordPop = spring({
              frame: frame - wordIndex * 3,
              fps,
              config: { damping: 14, mass: 0.5, stiffness: 140 },
            });
            return (
              <span
                key={`${word}-${wordIndex}`}
                style={{
                  display: "inline-block",
                  opacity: wordPop,
                  transform: `translateY(${(1 - wordPop) * 46}px) rotateZ(${(1 - wordPop) * -4}deg)`,
                  textShadow: style === "viral3d" ? `0 10px 36px ${withAlpha(accent, "55")}` : "none",
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
        <div
          style={{
            marginTop: height * 0.03,
            height: 5,
            width: `${Math.round((index + 1) / total * 100)}%`,
            borderRadius: 999,
            background: `linear-gradient(90deg, ${accent}, ${withAlpha(accent, "22")})`,
            marginLeft: alignRight ? "auto" : 0,
          }}
        />
      </div>
      <Flash frame={frame} color={palette[5] || "#ffffff"} />
    </AbsoluteFill>
  );
};

const Outro: React.FC<{
  text: string;
  palette: string[];
  style: string;
  displayFont: string;
  bodyFont: string;
  textCase: TextCase;
  width: number;
  height: number;
  fps: number;
}> = ({ text, palette, style, displayFont, bodyFont, textCase, width, height, fps }) => {
  const frame = useCurrentFrame();
  const accent = palette[1] || palette[0] || "#ec4899";
  const pop = spring({ frame, fps, config: { damping: 12, mass: 0.7, stiffness: 110 } });
  const ring = interpolate(frame, [0, fps * 1.6], [0.7, 1.5], clamp);
  const fontSize = Math.max(width * 0.06, Math.min(width * 0.13, (width * 1.7) / Math.max(10, text.length)));

  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center", padding: width * 0.09 }}>
      <div
        style={{
          position: "absolute",
          width: width * 0.62,
          height: width * 0.62,
          borderRadius: "50%",
          border: `2px solid ${withAlpha(accent, "55")}`,
          transform: `scale(${ring})`,
          opacity: 0.7,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: width * 0.42,
          height: width * 0.42,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${withAlpha(accent, "44")}, transparent 70%)`,
        }}
      />
      <div style={{ position: "relative", opacity: pop, transform: `scale(${0.9 + pop * 0.1})` }}>
        <div
          style={{
            fontFamily: `'${bodyFont}', sans-serif`,
            fontSize: width * 0.022,
            letterSpacing: "0.28em",
            textTransform: "uppercase",
            color: accent,
            marginBottom: height * 0.025,
          }}
        >
          ONE LAST THING
        </div>
        <h2
          style={{
            fontFamily: `'${displayFont}', sans-serif`,
            fontSize,
            lineHeight: 1.03,
            letterSpacing: style === "minimal" ? "-0.03em" : "0.005em",
            textTransform: textCase === "upper" ? "uppercase" : "none",
            margin: 0,
            maxWidth: "100%",
            overflowWrap: "break-word",
            textShadow: style === "viral3d" ? `0 20px 60px ${withAlpha(accent, "55")}` : "none",
          }}
        >
          {applyCase(text, textCase)}
        </h2>
        <div
          style={{
            marginTop: height * 0.045,
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            padding: `${height * 0.014}px ${width * 0.045}px`,
            borderRadius: 999,
            background: `linear-gradient(135deg, ${palette[0] || "#8b5cf6"}, ${accent})`,
            boxShadow: `0 18px 50px ${withAlpha(accent, "55")}`,
            fontFamily: `'${bodyFont}', sans-serif`,
            fontSize: width * 0.028,
            fontWeight: 700,
            letterSpacing: "0.04em",
          }}
        >
          SAVE THIS POST
        </div>
        <div
          style={{
            marginTop: height * 0.03,
            fontFamily: `'${bodyFont}', sans-serif`,
            fontSize: width * 0.018,
            letterSpacing: "0.18em",
            textTransform: "uppercase",
            opacity: 0.45,
          }}
        >
          made with VIBEKIT
        </div>
      </div>
      <Flash frame={frame} color={palette[5] || "#ffffff"} />
    </AbsoluteFill>
  );
};

const Progress: React.FC<{ frame: number; duration: number; palette: string[] }> = ({ frame, duration, palette }) => {
  const progress = interpolate(frame, [0, duration], [0, 1], clamp);
  return (
    <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 6, background: "rgba(255,255,255,0.12)" }}>
      <div
        style={{
          height: "100%",
          width: `${progress * 100}%`,
          background: `linear-gradient(90deg, ${palette[0] || "#8b5cf6"}, ${palette[1] || "#ec4899"})`,
        }}
      />
    </div>
  );
};

function cameraTransform(frame: number, duration: number, style: string) {
  if (style === "minimal") return "none";
  if (style === "documentary" || style === "cinematic") {
    const scale = interpolate(frame, [0, duration], [1.02, 1.09], clamp);
    return `scale(${scale})`;
  }
  const scale = interpolate(frame, [0, duration], [1.12, 1], clamp);
  const x = Math.sin(frame / 34) * 10;
  const y = Math.cos(frame / 46) * 8;
  return `scale(${scale}) translate(${x}px, ${y}px)`;
}

export const VibeVideo: React.FC<VibeProps> = (props) => {
  const frame = useCurrentFrame();
  const config = useVideoConfig();
  if (props.style === "explainer3d") {
    return <IsoVideo {...props} />;
  }
  const fps = props.fps || config.fps;
  const duration = props.durationInFrames || config.durationInFrames;
  const intro = Math.min(Math.round(fps * 1.6), Math.max(1, Math.round(duration * 0.2)));
  const outro = Math.min(Math.round(fps * 2.2), Math.max(1, Math.round(duration * 0.25)));
  const bodyLines = props.lines.length > 2 ? props.lines.slice(1, -1) : props.lines.slice(1);
  const bodyTotal = Math.max(1, duration - intro - outro);
  const perLine = bodyLines.length ? bodyTotal / bodyLines.length : bodyTotal;
  const cta = props.lines.length > 1 ? props.lines[props.lines.length - 1] : "Follow for more";

  return (
    <AbsoluteFill style={{ fontFamily: `'${props.bodyFont}', sans-serif`, color: props.style === "minimal" ? "#160f2a" : "#f8f5ff" }}>
      <FontFaces />
      <Background frame={frame} palette={props.palette} style={props.style} width={props.width} height={props.height} />
      <div style={{ position: "absolute", inset: 0, transform: cameraTransform(frame, duration, props.style) }}>
        <Sequence from={0} durationInFrames={Math.max(1, intro)}>
          <Hook
            text={props.title}
            index={0}
            total={props.lines.length}
            palette={props.palette}
            style={props.style}
            displayFont={props.displayFont}
            bodyFont={props.bodyFont}
            textCase={props.textCase}
            width={props.width}
            height={props.height}
            fps={fps}
          />
        </Sequence>

        {bodyLines.map((line, index) => {
          const start = intro + Math.round(index * perLine);
          const isLast = index === bodyLines.length - 1;
          const extra = isLast ? Math.max(0, duration - outro - start) : Math.round(perLine);
          return (
            <Sequence key={`${line}-${index}`} from={start} durationInFrames={Math.max(1, extra)}>
              <Line
                text={line}
                index={index + 1}
                total={bodyLines.length + 1}
                palette={props.palette}
                style={props.style}
                displayFont={props.displayFont}
                bodyFont={props.bodyFont}
                textCase={props.textCase}
                width={props.width}
                height={props.height}
                fps={fps}
              />
            </Sequence>
          );
        })}

        <Sequence from={Math.max(0, duration - outro)} durationInFrames={Math.max(1, outro)}>
          <Outro
            text={cta}
            palette={props.palette}
            style={props.style}
            displayFont={props.displayFont}
            bodyFont={props.bodyFont}
            textCase={props.textCase}
            width={props.width}
            height={props.height}
            fps={fps}
          />
        </Sequence>
      </div>
      <Progress frame={frame} duration={duration} palette={props.palette} />
      <Grain />
    </AbsoluteFill>
  );
};
