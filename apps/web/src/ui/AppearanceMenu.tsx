import { useRef, useState } from 'react';
import { Contrast } from 'lucide-react';
import { setCompact, appearanceOptions, applyAppearance, readAppearance, saveAppearance } from './appearance';

export default function AppearanceMenu() {
  const [appearance, setAppearance] = useState(() => readAppearance(() => window.localStorage));
  const menu = useRef<HTMLDetailsElement>(null);
  const trigger = useRef<HTMLElement>(null);

  function close() {
    if (menu.current) menu.current.open = false;
    trigger.current?.focus();
  }

  return <details ref={menu} className="appearance-menu" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
  }} onKeyDown={event => {
    if (event.key === 'Escape' && menu.current?.open) {
      event.preventDefault();
      close();
    }
  }}>
    <summary ref={trigger} aria-label="Appearance" title="Appearance"><Contrast size={18} aria-hidden="true"/></summary>
    <fieldset>
      <legend>Appearance</legend>
      {appearanceOptions.map(({ value, label }) => <label key={value}>
        <input type="radio" name="appearance" value={value} checked={appearance === value}
          onChange={() => {
            setAppearance(value);
            applyAppearance(document.documentElement, value);
            saveAppearance(() => window.localStorage, value);
          }}/>
        {label}
      </label>)}
      <label className="density-setting">
        <input type="checkbox" defaultChecked={document.documentElement.dataset.density === 'compact'}
          onChange={event => setCompact(event.currentTarget.checked)}/>
        Compact desktop rows
      </label>
    </fieldset>
  </details>;
}
