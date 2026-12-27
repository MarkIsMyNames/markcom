import axe, { type AxeResults } from 'axe-core';
import { afterEach, expect } from 'vitest';
import { userEvent } from 'vitest/browser';

const INTERACTIVE: string = 'a[href], button, input, select, textarea, summary, [tabindex="0"]';

/** Storybook's add-on checks each story at rest; this puts the pointer on every control in turn. */
afterEach(async (): Promise<void> => {
  for (const control of document.body.querySelectorAll(INTERACTIVE)) {
    if (!canBeHovered(control)) {
      continue;
    }
    await userEvent.hover(control);
    // Hovering changes only how a control looks, so contrast is the one rule that can newly fail.
    const { violations }: AxeResults = await axe.run(control, { runOnly: ['color-contrast'] });
    expect(violations, `hovering over "${control.textContent}"`).toEqual([]);
  }
});

/** False for hidden controls, disabled ones and a skip link that waits above the page. */
function canBeHovered(control: Element): boolean {
  return (
    control.checkVisibility() &&
    !control.matches(':disabled') &&
    control.getBoundingClientRect().bottom > 0
  );
}
