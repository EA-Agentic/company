import { createPortal } from 'react-dom';
import { useId, useState, type ComponentPropsWithRef } from 'react';

type Props = Omit<ComponentPropsWithRef<'textarea'>, 'value'> & {
    value: string;
    minimum: number;
};

// Mirror the existing trimmed draft checks without changing native form validation.
export function GuidedTextarea({ minimum, value, dir = 'auto', ...props }: Props) {
    const id = useId();
    const [focused, setFocused] = useState(false);
    const missing = Math.max(0, minimum - value.trim().length);
    const threshold = value.length === 0 ? '' : missing === 0
        ? 'Minimum length met.'
        : `At least ${minimum} characters required after trimming spaces.`;
    const description = [props['aria-describedby'], id].filter(Boolean).join(' ');
    return <>
        <textarea {...props} dir={dir} value={value} aria-describedby={description}
            onFocus={event => { setFocused(true); props.onFocus?.(event); }}
            onBlur={event => { setFocused(false); props.onBlur?.(event); }}/>
        <small id={id} className="ux-writing-hint" aria-hidden="true">
            {missing > 0
                ? `Add ${missing} more character${missing === 1 ? '' : 's'} (minimum ${minimum} after trimming spaces).`
                : `Minimum length met (${minimum} characters).`}
        </small>
        {/* Keep live text outside the wrapping label so its accessible name stays stable. */}
        {focused && createPortal(
            <span className="visually-hidden" role="status" aria-atomic="true">{threshold}</span>,
            document.body
        )}
    </>;
}
