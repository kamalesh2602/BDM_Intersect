/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Segoe UI"', 'system-ui', '-apple-system', 'sans-serif'],
      },
      colors: {
        brand: {
          50: '#f4f7fb',
          100: '#e8eef6',
          600: '#2f5f8f',
          700: '#244d75',
          900: '#16324d',
        }
      },
      boxShadow: {
        panel: '0 1px 2px rgba(16,24,40,0.04), 0 1px 3px rgba(16,24,40,0.08)',
      }
    },
  },
  plugins: [],
}
