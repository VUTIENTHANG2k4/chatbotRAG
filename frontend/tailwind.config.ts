import type { Config } from "tailwindcss";

// Tokens mirror the Figma file "Legal RAG — UI Redesign".
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: "#F6F5F1",
          side: "#FBFAF7",
          muted: "#EFEDE6",
        },
        line: "#E4E1D8",
        ink: {
          DEFAULT: "#1B2333",
          2: "#4B5565",
          3: "#8A919E",
        },
        brand: {
          50: "#F3F6FA",
          100: "#E9EEF5",
          200: "#D3DDEA",
          400: "#6F88AB",
          500: "#3B5A85",
          600: "#1F3A5F",
          700: "#17304F",
          900: "#0F2038",
        },
        cite: {
          DEFAULT: "#9A5B07",
          soft: "#FDF3DF",
          line: "#F1DCAE",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        serif: ["var(--font-lora)", "Georgia", "serif"],
      },
      boxShadow: {
        card: "0 2px 8px rgba(27, 35, 51, 0.04)",
        composer: "0 6px 20px rgba(27, 35, 51, 0.07)",
      },
      animation: {
        "fade-in": "fadeIn 0.3s ease-out",
        pulse: "pulse 1.4s ease-in-out infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
