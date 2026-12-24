import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#0b1220", 900: "#0f172a", 800: "#1e293b", 700: "#334155" },
        teal: { 700: "#0f766e", 600: "#0d9488" },
      },
    },
  },
  plugins: [],
};

export default config;
