/** Where Playwright finds Storybook's static build and the built app. */
export const STORYBOOK_URL: string = 'http://localhost:6006';
export const APP_URL: string = 'http://localhost:4173';
/** The modes every story and page is checked in. */
export const COLOR_SCHEMES: readonly ('light' | 'dark')[] = ['light', 'dark'];
/** Every story, relative to the project's .storybook folder. */
export const STORIES: string = '../src/**/*.stories.tsx';
