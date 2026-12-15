import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "var(--xpay-ink)",
        body: "#33415C",
        muted: "var(--xpay-text-muted)",
        subtle: "#94A3B8",
        line: "var(--xpay-border)",
        lineStrong: "#C7D2DF",
        surface: "var(--xpay-bg)",
        bg: "var(--xpay-bg-subtle)",
        blue: "#0070E0",
        blueHover: "#005FC2",
        bluePressed: "#00429A",
        blueTint: "#E8F1FC",
        blueDeep: "#003087",
        amber: "#F59E0B",
        amberTint: "#FFF4E0",
        success: "#067647",
        successTint: "#E7F6EE",
        warning: "#B45309",
        warningTint: "#FDF1E3",
        danger: "#B42318",
        dangerTint: "#FDECEA",
        primary: { DEFAULT: "var(--xpay-primary)", hover: "var(--xpay-primary-hover)" },
        accent: { DEFAULT: "var(--xpay-accent)", hover: "var(--xpay-accent-hover)" },
      },
    },
  },
  plugins: [],
};
export default config;
