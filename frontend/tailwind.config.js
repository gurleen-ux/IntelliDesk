export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
      },
      colors: {
        theme: {
          bg: 'var(--bg-main)',
          sidebar: 'var(--bg-sidebar)',
          card: 'var(--bg-card)',
          elevated: 'var(--bg-elevated)',
          primary: 'var(--text-primary)',
          secondary: 'var(--text-secondary)',
          border: 'var(--border-color)',
          accent: 'var(--accent-color)',
          'accent-hover': 'var(--accent-hover)',
          hover: 'var(--hover-bg)',
          input: 'var(--input-bg)',
        },
        palette: {
          lightBg: '#F5F7FA',
          lightSidebar: '#FFFFFF',
          lightCard: '#FFFFFF',
          lightText: '#1D2939',
          lightSecondary: '#667085',
          lightBorder: '#E4E7EC',
          lightAccent: '#355C7D',
          lightHover: '#F0F3F7',

          darkBg: '#111827',
          darkSidebar: '#151D2B',
          darkCard: '#1B2636',
          darkElevated: '#243247',
          darkText: '#F1F5F9',
          darkSecondary: '#A7B3C5',
          darkBorder: '#344256',
          darkAccent: '#7CA8D0',
          darkHover: '#26364A',
        },
      },
      boxShadow: {
        'card': '0 1px 3px 0 rgba(0, 0, 0, 0.05), 0 1px 2px -1px rgba(0, 0, 0, 0.05)',
        'card-hover': '0 4px 6px -1px rgba(0, 0, 0, 0.07), 0 2px 4px -2px rgba(0, 0, 0, 0.07)',
        'elevated': '0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -4px rgba(0, 0, 0, 0.1)',
      },
    },
  },
  plugins: [],
};
