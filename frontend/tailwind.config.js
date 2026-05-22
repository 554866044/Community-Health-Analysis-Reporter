/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["Space Grotesk", "sans-serif"],
        body: ["IBM Plex Sans", "sans-serif"],
      },
      colors: {
        panel: "#fff8ee",
        ink: "#0f172a",
      },
      boxShadow: {
        panel: "0 20px 45px -30px rgba(15,23,42,0.35)",
      },
    },
  },
  plugins: [],
};
