import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "var(--ink)",
        paper: "var(--paper)",
        canvas: "var(--canvas)",
        rail: "var(--rail)",
        panel: "var(--panel)",
        raised: "var(--raised)",
        line: "var(--line)",
        mute: "var(--mute)",
        brass: "var(--brass)",
        jade: "var(--jade)",
        rose: "var(--rose)",
        amber: "var(--amber)",
        steel: "var(--steel)",
      },
      fontFamily: {
        display: ["var(--font-display)", "Georgia", "serif"],
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      boxShadow: {
        panel: "0 1px 0 rgba(255,255,255,0.04) inset, 0 18px 40px rgba(0,0,0,0.18)",
      },
      letterSpacing: {
        kicker: "0.18em",
      },
    },
  },
  plugins: [],
};

export default config;
