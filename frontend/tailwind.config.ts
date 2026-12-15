import type { Config } from "tailwindcss";

// The Flutter app's look: Material 3 seeded from indigo, light and dark. The gray, indigo and white classes the pages
// already use point at its colour roles (app/globals.css), so every page follows the theme without changes.
const role = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        white: role("surface-lowest"),
        gray: {
          50: role("surface"), 100: role("surface-container"), 200: role("surface-container-highest"),
          300: role("outline-variant"), 400: role("outline"), 500: role("on-surface-variant"),
          600: role("on-surface-variant"), 700: role("on-surface"), 800: role("on-surface"), 900: role("on-surface"),
        },
        indigo: {
          50: role("primary-container-soft"), 100: role("primary-container"), 200: role("primary-container"),
          300: role("primary"), 400: role("primary"), 500: role("primary"), 600: role("primary"),
          700: role("primary-strong"), 800: role("primary-strong"), 900: role("on-primary-container"),
        },
        surface: {
          DEFAULT: role("surface"), lowest: role("surface-lowest"), low: role("surface-container-low"),
          container: role("surface-container"), high: role("surface-container-high"),
        },
        primary: { DEFAULT: role("primary"), container: role("primary-container") },
        "on-primary": role("on-primary"),
        "on-primary-container": role("on-primary-container"),
        secondary: { container: role("secondary-container") },
        "on-secondary-container": role("on-secondary-container"),
        "on-surface": { DEFAULT: role("on-surface"), variant: role("on-surface-variant") },
        outline: { DEFAULT: role("outline"), variant: role("outline-variant") },
      },
      fontFamily: { sans: ["var(--font-roboto)", "system-ui", "sans-serif"] },
      borderRadius: { xl: "12px", "2xl": "16px", "3xl": "28px" },
    },
  },
  plugins: [],
};
export default config;
