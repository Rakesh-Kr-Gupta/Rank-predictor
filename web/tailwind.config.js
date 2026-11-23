/** PraveshIQ design tokens. */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0A0F2C", 900: "#111842", 800: "#1B2358", 700: "#2A3470", 500: "#5B648F", 400: "#8189AE", 300: "#B3B8D1", 200: "#D9DCEA", 100: "#EEF0F7", 50: "#F7F8FC" },
        royal: { 50: "#EEF1FF", 100: "#DFE4FF", 200: "#C2CAFF", 300: "#99A5FF", 400: "#6E7BF6", 500: "#4A57E8", 600: "#3742CF", 700: "#2D35A6", 800: "#262E83", 900: "#1F2566" },
        saffron: { 50: "#FFF7EA", 100: "#FEEACB", 300: "#F9C46B", 500: "#F2A12A", 600: "#D9850F", 700: "#B0680B" },
        emerald: { 50: "#E8F8F1", 500: "#12A07A", 600: "#0C8564", 700: "#0A6A50" },
        rose: { 50: "#FDEDEF", 500: "#DC3D52", 600: "#BE2C40" },
        amber: { 50: "#FFF8E6", 500: "#E5A000", 700: "#8F6400" },
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ['"Inter Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(10,15,44,.04), 0 8px 24px -12px rgba(10,15,44,.12)",
        lift: "0 2px 4px rgba(10,15,44,.05), 0 18px 40px -18px rgba(45,53,166,.35)",
        glow: "0 0 0 1px rgba(74,87,232,.12), 0 12px 32px -8px rgba(74,87,232,.35)",
      },
      borderRadius: { xl: "14px", "2xl": "20px", "3xl": "28px" },
      keyframes: { "fade-up": { "0%": { opacity: 0, transform: "translateY(8px)" }, "100%": { opacity: 1, transform: "none" } } },
      animation: { "fade-up": "fade-up .45s ease-out both" },
    },
  },
  plugins: [],
};
