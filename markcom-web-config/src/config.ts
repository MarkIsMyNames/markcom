/** Where Playwright finds the built app. */
export const APP_URL: string = 'http://localhost:4173';
/** The modes every story is checked in. */
export const COLOR_SCHEMES: readonly ('light' | 'dark')[] = ['light', 'dark'];
/** Every story, relative to the project's .storybook folder. */
export const STORIES: string = '../src/**/*.stories.tsx';
