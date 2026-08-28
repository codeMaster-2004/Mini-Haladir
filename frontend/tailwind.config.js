/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: ["class"],
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#07080a",
          900: "#0c0e12",
          800: "#12151c",
          700: "#1a1f29",
          600: "#252b38",
        },
        line: "#232a36",
        sand: "#d7a13b",
        mist: "#9aa3b2",
      },
      fontFamily: {
        sans: ["var(--font-geist-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-geist-mono)", "ui-monospace", "monospace"],
      },
      boxShadow: {
        panel: "0 0 0 1px rgba(255,255,255,0.04), 0 24px 60px rgba(0,0,0,0.35)",
      },
    },
  },
  plugins: [],
};
