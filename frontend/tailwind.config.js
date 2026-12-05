/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#060B16',
          900: '#0B1222',
          850: '#101A2E',
          800: '#15223B',
          700: '#1E2E4E',
        },
      },
    },
  },
  plugins: [],
}
