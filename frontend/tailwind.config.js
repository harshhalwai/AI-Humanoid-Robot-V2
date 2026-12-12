/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        dark: {
          bg: '#090D16',
          card: '#0F1624',
          border: '#1E293B',
          text: '#F8FAFC',
          muted: '#94A3B8',
        },
        light: {
          bg: '#F8FAFC',
          card: '#FFFFFF',
          border: '#E2E8F0',
          text: '#0F172A',
          muted: '#64748B',
        },
        brand: {
          emerald: '#10B981',
          teal: '#14B8A6',
          purple: '#8B5CF6',
          amber: '#F59E0B',
          blue: '#3B82F6',
        },
      },
    },
  },
  plugins: [],
};
