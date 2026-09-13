// Stroke icons on a 24px grid, sized by the `s` prop. Inline SVG rather than a
// font or sprite so they inherit currentColor and stay crisp at any zoom.
interface P {
  s?: number;
}

const base = (s: number) => ({
  width: s,
  height: s,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
});

export const IconSearch = ({ s = 20 }: P) => (
  <svg {...base(s)}>
    <circle cx="11" cy="11" r="7" />
    <path d="M20 20l-3.6-3.6" />
  </svg>
);

export const IconBasket = ({ s = 20 }: P) => (
  <svg {...base(s)}>
    <path d="M3 9h18l-1.6 10.2a2 2 0 0 1-2 1.8H6.6a2 2 0 0 1-2-1.8L3 9Z" />
    <path d="M8 9V6.5a4 4 0 0 1 8 0V9" />
  </svg>
);

export const IconLayers = ({ s = 20 }: P) => (
  <svg {...base(s)}>
    <path d="M12 3 3 8l9 5 9-5-9-5Z" />
    <path d="M3 12l9 5 9-5" />
    <path d="M3 16.5l9 5 9-5" />
  </svg>
);

export const IconSun = ({ s = 20 }: P) => (
  <svg {...base(s)}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4" />
  </svg>
);

export const IconMoon = ({ s = 20 }: P) => (
  <svg {...base(s)}>
    <path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5Z" />
  </svg>
);

export const IconPot = ({ s = 18 }: P) => (
  <svg {...base(s)} strokeWidth={1.8}>
    <path d="M4 10h16l-1.4 9a2 2 0 0 1-2 1.7H7.4a2 2 0 0 1-2-1.7L4 10Z" />
    <path d="M8.5 10V7a3.5 3.5 0 0 1 7 0v3" />
  </svg>
);

export const IconBack = ({ s = 14 }: P) => (
  <svg {...base(s)} strokeWidth={2}>
    <path d="M15 5l-7 7 7 7" />
  </svg>
);

export const IconX = ({ s = 12 }: P) => (
  <svg {...base(s)} strokeWidth={2}>
    <path d="M6 6l12 12M18 6L6 18" />
  </svg>
);
