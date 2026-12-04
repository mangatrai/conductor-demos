// Orkes brand palette (orkes.io), shared by every page of the demo site. Load right after the Tailwind CDN.
tailwind.config = { theme: { extend: {
  fontFamily: { sans: ['"Anek Latin"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'] },
  colors: {
    brand: { 50: '#f5f4ff', 75: '#e9e8ff', 100: '#dddcf4', 200: '#cdccff', 300: '#baaeff', 400: '#835edd',
             500: '#6c37bd', 600: '#492687', 700: '#342960', 800: '#27223d', 900: '#161526' },
    aqua: { 50: '#f0fbfc', 100: '#d6f3f8', 300: '#8be0f7', 400: '#1dcaff', 500: '#13afe4', 700: '#0c80ad' },
    ink: { 50: '#f6f8fb', 100: '#eef0f5', 200: '#dcdfe8', 300: '#ccd1dc', 400: '#a2a8b5', 500: '#7a8296',
           600: '#57637f', 700: '#2a3350', 800: '#1e2941', 900: '#0d1224' },
    ok: { 50: '#e8f7f1', 100: '#cdeee1', 400: '#60d3b3', 500: '#2daa86', 700: '#1d7a5f' },
    warn: { 50: '#fff5e8', 100: '#ffe7c7', 500: '#f9911e', 700: '#9a5300' },
    bad: { 50: '#fdeef0', 100: '#fbd5db', 500: '#ef546b', 700: '#af2e47' },
  },
} } };
