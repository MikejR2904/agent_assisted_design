/** The colours stand in src/app/globals.css, once for light and once for dark. */
const from = (name) => `rgb(var(--${name}) / <alpha-value>)`;
/** Colours for kinds of things, such as file types: one shade each, readable in both. */
const kind = (name) => ({ 200: from(name), 300: from(name), 400: from(name), 900: from(name) });

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: from('page'),
          raised: from('side'),
          elevated: from('soft'),
          overlay: from('line'),
          card: from('card'),
          bubble: from('bubble'),
        },
        // From the strongest text to the faintest.
        gray: {
          100: from('ink-1'),
          200: from('ink-1'),
          300: from('ink-2'),
          400: from('ink-3'),
          500: from('ink-4'),
          600: from('ink-4'),
          700: from('ink-6'),
        },
        accent: {
          DEFAULT: from('yellow'),
          hover: from('yellow-hover'),
          muted: from('soft'),
        },
        'on-accent': from('on-yellow'),
        success: from('good'),
        warning: from('warn'),
        error: from('bad'),
        purple: kind('violet'),
        blue: kind('sky'),
        sky: kind('sky'),
        teal: kind('good'),
        green: kind('good'),
        yellow: kind('warn'),
        orange: kind('warn'),
        red: kind('bad'),
        gate: {
          active: from('yellow'),
          complete: from('good'),
          pending: from('ink-6'),
        },
      },
      // Yellow is too light to read on white, so words in it are darker than areas in it.
      textColor: { accent: { DEFAULT: from('yellow-text'), hover: from('yellow-text') } },
      fontFamily: {
        mono: ['"JetBrains Mono"', '"Fira Code"', 'monospace'],
        sans: ['"Source Sans 3"', 'system-ui', 'sans-serif'],
        serif: ['"Source Serif 4"', 'Georgia', 'serif'],
      },
      // Small text is still text: nothing on the page is smaller than this.
      fontSize: { xs: ['0.8125rem', '1.2rem'] },
      // Fields and buttons, then boxes, then the message field.
      borderRadius: { sm: '2px', DEFAULT: '3px', md: '4px', lg: '5px', xl: '7px', '2xl': '12px' },
      // Only what floats over the page throws a shadow.
      boxShadow: {
        float: '0 6px 24px rgb(0 0 0 / 0.14)',
      },
      animation: {
        'thinking': 'pulse 1.5s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'stream': 'fadeIn 0.1s ease-in',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
    },
  },
  plugins: [],
};
