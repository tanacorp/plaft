module.exports = {
  content: ["./templates/**/*.html", "./core/**/*.py", "./clientes/**/*.py", "./personal/**/*.py", "./operaciones/**/*.py"],
  theme: {
    extend: {
      fontFamily: {
        sans:    ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        display: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
      },
      colors: {
        tinta: { 900: "#0B1F33", 800: "#0F2A44", 700: "#17395A", 600: "#1E4A73" },
        oro:   { 300: "#E8CC85", 400: "#D9B45B", 500: "#C79A3A", 600: "#A67C28" },
      },
      boxShadow: {
        "gold-sm": "0 2px 8px rgba(217,180,91,0.25)",
        "gold":    "0 4px 16px rgba(217,180,91,0.35)",
        "navy":    "0 4px 16px rgba(11,31,51,0.25)",
      },
    },
  },
  plugins: [require("@tailwindcss/forms")],
};
