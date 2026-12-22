export const appearanceOptions = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
] as const;

export type Appearance = typeof appearanceOptions[number]['value'];
const storageKey = 'agentic-company:appearance';

export function readAppearance(storage: () => Pick<Storage, 'getItem'>): Appearance {
  try {
    const saved = storage().getItem(storageKey);
    return appearanceOptions.find(option => option.value === saved)?.value ?? 'system';
  } catch {
    return 'system';
  }
}

export function applyAppearance(root: HTMLElement, appearance: Appearance): void {
  root.dataset.appearance = appearance;
}

export function saveAppearance(storage: () => Pick<Storage, 'setItem'>, appearance: Appearance): void {
  try {
    storage().setItem(storageKey, appearance);
  } catch {
    // The current tab can still use the selected appearance.
  }
}

const densityKey = 'agentic-company:density';

export function initDensity(root: HTMLElement) {
  try {
    root.dataset.density = window.localStorage.getItem(densityKey) === 'compact' ? 'compact' : 'comfortable';
  } catch {
    root.dataset.density = 'comfortable';
  }
}

export function setCompact(compact: boolean) {
  const value = compact ? 'compact' : 'comfortable';
  document.documentElement.dataset.density = value;
  try { window.localStorage.setItem(densityKey, value); } catch { /* Tab preference only. */ }
}
