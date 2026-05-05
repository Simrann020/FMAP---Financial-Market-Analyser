/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg:      '#080d1a',
        surface: '#0f172a',
        card:    '#111827',
        border:  '#1e293b',
        muted:   '#64748b',
        accent:  '#38bdf8',
        green:   '#34d399',
        red:     '#f87171',
        purple:  '#a78bfa',
        amber:   '#fbbf24',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
