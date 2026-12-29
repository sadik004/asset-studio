"use client";

import {
  motion,
  useInView,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from "framer-motion";
import { useEffect, useId, useRef } from "react";

type HeroTheme = "white" | "yellow" | "sky" | "black";

const ISOMETRIC_ANGLE = Math.PI / 6;
const ANGLE_RADIUS = 88;
const ANGLE_VERTEX = { x: 443.9, y: 0.58 };
const ANGLE_START = { x: ANGLE_VERTEX.x + ANGLE_RADIUS, y: ANGLE_VERTEX.y };
const ANGLE_END = {
  x: ANGLE_VERTEX.x + ANGLE_RADIUS * Math.cos(ISOMETRIC_ANGLE),
  y: ANGLE_VERTEX.y + ANGLE_RADIUS * Math.sin(ISOMETRIC_ANGLE),
};
const ANGLE_LABEL = {
  x: ANGLE_VERTEX.x + (ANGLE_RADIUS + 18) * Math.cos(ISOMETRIC_ANGLE / 2),
  y: ANGLE_VERTEX.y + (ANGLE_RADIUS + 18) * Math.sin(ISOMETRIC_ANGLE / 2),
};
const ANGLE_ARROW = "M0 0 8-3v6Z";

const STROKE_PATH = [
  // C
  "M28.21 240.58 L0.50 224.58 V192.58 L111.35 128.58 L166.78 160.58 V192.58 L83.64 240.58",
  "M166.78 160.58 L0.50 256.58 V288.58 L111.35 352.58 L166.78 320.58 L222.20 352.58 L333.05 288.58 V256.58 L277.63 224.58 L166.78 288.58 L0.50 192.58",
  "M0.50 256.58 L111.35 320.58 L166.78 288.58 L222.20 320.58 L333.05 256.58",
  "M111.35 320.58 V352.58",
  "M166.78 288.58 V320.58",
  "M222.20 320.58 V352.58",
  // D
  "M499.33 96.58 L554.76 128.58 V160.58 L388.48 256.58 L166.78 128.58 V96.58 L333.05 0.58 L499.33 96.58",
  "M166.78 96.58 L388.48 224.58 L554.76 128.58",
  "M527.04 112.58 L554.76 96.58 V64.58 L443.90 0.58 L277.63 96.58 L388.48 160.58 L554.76 64.58",
  "M305.34 112.58 L388.48 64.58 L471.62 112.58",
  "M388.48 224.58 V256.58",
  "M388.48 32.58 V64.58",
].join("");

const PALETTE: Record<
  HeroTheme,
  {
    stroke: string;
    pattern: string;
    guide: string;
    face: string;
    glowStart: string;
    glowEnd: string;
    dim: string;
  }
> = {
  yellow: {
    stroke: "rgba(15, 23, 42, 0.16)",
    pattern: "rgba(15, 23, 42, 0.09)",
    guide: "rgba(15, 23, 42, 0.11)",
    face: "rgba(253, 224, 71, 0.45)",
    glowStart: "rgba(15, 23, 42, 0.48)",
    glowEnd: "rgba(15, 23, 42, 0)",
    dim: "rgba(15, 23, 42, 0.35)",
  },
  black: {
    stroke: "rgba(255, 255, 255, 0.14)",
    pattern: "rgba(255, 255, 255, 0.07)",
    guide: "rgba(255, 255, 255, 0.09)",
    face: "rgba(10, 10, 10, 0.55)",
    glowStart: "rgba(253, 224, 71, 0.55)",
    glowEnd: "rgba(253, 224, 71, 0)",
    dim: "rgba(255, 255, 255, 0.32)",
  },
  sky: {
    stroke: "rgba(15, 23, 42, 0.14)",
    pattern: "rgba(15, 23, 42, 0.07)",
    guide: "rgba(15, 23, 42, 0.10)",
    face: "rgba(125, 211, 252, 0.45)",
    glowStart: "rgba(15, 23, 42, 0.42)",
    glowEnd: "rgba(15, 23, 42, 0)",
    dim: "rgba(15, 23, 42, 0.32)",
  },
  white: {
    stroke: "rgba(15, 23, 42, 0.12)",
    pattern: "rgba(15, 23, 42, 0.06)",
    guide: "rgba(15, 23, 42, 0.09)",
    face: "rgba(255, 255, 255, 0.65)",
    glowStart: "rgba(15, 23, 42, 0.38)",
    glowEnd: "rgba(15, 23, 42, 0)",
    dim: "rgba(15, 23, 42, 0.28)",
  },
};

export function HeroIsometricShadow({ theme }: { theme: HeroTheme }) {
  const rawId = useId().replace(/:/g, "");
  const ids = {
    facePattern: `hero-iso-pattern-${rawId}`,
    faceFill: `hero-iso-face-${rawId}`,
    stroke: `hero-iso-stroke-${rawId}`,
    radialGradient: `hero-iso-glow-${rawId}`,
  };

  const ref = useRef<SVGSVGElement>(null);
  const shouldReduceMotion = useReducedMotion();
  const isInView = useInView(ref, { margin: "80px" });

  const mouseX = useMotionValue(0.5);
  const mouseY = useMotionValue(0.5);

  const cx = useSpring(useTransform(mouseX, [0, 1], [0, 556]), {
    stiffness: 260,
    damping: 30,
    mass: 0.15,
  });
  const cy = useSpring(useTransform(mouseY, [0, 1], [0, 354]), {
    stiffness: 260,
    damping: 30,
    mass: 0.15,
  });

  useEffect(() => {
    if (shouldReduceMotion || !isInView) return;
    if (typeof window === "undefined") return;
    if (window.matchMedia("(hover: none)").matches) return;

    const handleMouseMove = (e: MouseEvent) => {
      mouseX.set(e.clientX / window.innerWidth);
      mouseY.set(e.clientY / window.innerHeight);
    };
    window.addEventListener("mousemove", handleMouseMove, { passive: true });
    return () => window.removeEventListener("mousemove", handleMouseMove);
  }, [shouldReduceMotion, isInView, mouseX, mouseY]);

  const colors = PALETTE[theme];

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-0 flex items-center justify-center overflow-hidden select-none"
      style={{
        maskImage:
          "radial-gradient(ellipse 80% 78% at 50% 54%, black 35%, transparent 100%)",
        WebkitMaskImage:
          "radial-gradient(ellipse 80% 78% at 50% 54%, black 35%, transparent 100%)",
      }}
    >
      <svg
        ref={ref}
        className="h-auto w-[1080px] max-w-[115vw] translate-y-6 overflow-visible opacity-90 sm:w-[1180px]"
        viewBox="0 0 556 354"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <pattern
            id={ids.facePattern}
            x="0"
            y="0"
            width="10"
            height="10"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M-1 1l2 -2M0 10l10 -10M9 11l2 -2"
              stroke={colors.pattern}
              strokeWidth="1"
            />
          </pattern>

          <g id={ids.faceFill}>
            <path d="M333.05 256.58L222.20 320.58L166.78 288.58L277.63 224.58L333.05 256.58Z" />
            <path d="M388.48 32.58L277.63 96.58L388.48 160.58L499.33 96.58L554.76 128.58L388.48 224.58L166.78 96.58L333.05 0.58L388.48 32.58Z" />
            <path d="M166.78 288.58L111.35 320.58L0.50 256.58L55.93 224.58L166.78 288.58Z" />
            <path d="M554.76 64.58L499.33 96.58L388.48 32.58L443.90 0.58L554.76 64.58Z" />
            <path d="M166.78 160.58L55.93 224.58L0.50 192.58L111.35 128.58L166.78 160.58Z" />
          </g>

          <path id={ids.stroke} d={STROKE_PATH} />

          <motion.radialGradient
            id={ids.radialGradient}
            cx={cx}
            cy={cy}
            r="220"
            gradientUnits="userSpaceOnUse"
          >
            <stop stopColor={colors.glowStart} />
            <stop offset="1" stopColor={colors.glowEnd} stopOpacity="0" />
          </motion.radialGradient>
        </defs>

        {/* Isometric construction guides */}
        <g stroke={colors.guide} strokeWidth="1" strokeDasharray="4 2">
          <path d="M-477.55 756.57L1254.51 -243.41" />
          <path d="M977.37 788.58L-754.67 -211.42" />
          <path d="M1143.65 692.58L-588.39 -307.42" />
        </g>

        {/* Extruded side faces */}
        <g fill={colors.face} fillRule="evenodd" clipRule="evenodd">
          <path d="M166.78 160.58L55.93 224.58L0.50 192.58V224.58L55.93 256.58L166.78 192.58V160.58Z" />
          <path d="M166.78 288.58L111.35 320.58L0.50 256.58V288.58L111.35 352.58L166.78 320.58L222.20 352.58L333.05 288.58V256.58L222.20 320.58L166.78 288.58Z" />
          <path d="M388.48 224.58L166.78 96.58V128.58L388.48 256.58L554.76 160.58V128.58L388.48 224.58Z" />
          <path d="M388.48 32.58L277.63 96.58V128.58L388.48 64.58L499.33 128.58L554.75 96.58V64.58L499.33 96.58L388.48 32.58Z" />
        </g>

        {/* Top hatched faces */}
        <use href={`#${ids.faceFill}`} fill={colors.face} />
        <use href={`#${ids.faceFill}`} fill={`url(#${ids.facePattern})`} />

        {/* Base wireframe + cursor-reactive spotlight stroke */}
        <use href={`#${ids.stroke}`} stroke={colors.stroke} strokeWidth="1.1" />
        <use
          href={`#${ids.stroke}`}
          stroke={`url(#${ids.radialGradient})`}
          strokeWidth="1.4"
        />

        {/* 30° isometric callout */}
        <g
          className="max-sm:hidden"
          fill="none"
          stroke={colors.dim}
          strokeWidth="1"
          strokeLinejoin="round"
        >
          <path
            d={`M${ANGLE_VERTEX.x} ${ANGLE_VERTEX.y}H${ANGLE_START.x + 12}`}
          />
          <path
            d={`M${ANGLE_START.x} ${ANGLE_START.y}A${ANGLE_RADIUS} ${ANGLE_RADIUS} 0 0 1 ${ANGLE_END.x} ${ANGLE_END.y}`}
          />
          <path
            fill={colors.face}
            d={ANGLE_ARROW}
            transform={`translate(${ANGLE_START.x} ${ANGLE_START.y}) rotate(90)`}
          />
          <path
            fill={colors.face}
            d={ANGLE_ARROW}
            transform={`translate(${ANGLE_END.x} ${ANGLE_END.y}) rotate(-60)`}
          />
          <text
            fill={colors.dim}
            className="font-mono"
            x={ANGLE_LABEL.x}
            y={ANGLE_LABEL.y}
            stroke="none"
            fontSize="12"
            textAnchor="middle"
            dominantBaseline="central"
          >
            30°
          </text>
        </g>
      </svg>
    </div>
  );
}
