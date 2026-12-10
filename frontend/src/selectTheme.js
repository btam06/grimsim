// react-select draws in its own light colours, but its options' text is the
// page's - white in dark mode, on its white menu. These follow the page's
// colour scheme instead: Canvas and CanvasText are the system's background
// and text (dark ones in dark mode), the greys mixes of the two.
const mix = (color, percent) => `color-mix(in srgb, ${color} ${percent}%, Canvas)`

const BLUE = '#2684ff'

const COLORS = {
  primary: BLUE,
  primary75: mix(BLUE, 75),
  primary50: mix(BLUE, 50),
  primary25: mix(BLUE, 25),
  danger: '#de350b',
  dangerLight: mix('#de350b', 25),
  neutral0: 'Canvas',
  ...Object.fromEntries(
    [5, 10, 20, 30, 40, 50, 60, 70, 80, 90].map((n) => [`neutral${n}`, mix('CanvasText', n)])
  ),
}

export const selectTheme = (theme) => ({ ...theme, colors: { ...theme.colors, ...COLORS } })
