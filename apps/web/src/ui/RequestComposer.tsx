import type {ReactNode, Ref} from 'react';

export function RequestComposerLabel({htmlFor, children, className}: {
    htmlFor: string;
    children: ReactNode;
    className?: string;
}) {
    return <label htmlFor={htmlFor} className={className}>{children}</label>;
}

export function DraftCapacity({id, value, limit}: {id: string; value: string; limit: number}) {
    const remaining = limit - value.length;
    return <small id={id} hidden={remaining > 100}>
        {remaining < 0 ? `Over the limit by ${-remaining}` : remaining === 0
            ? 'Character limit reached' : `${remaining} character${remaining === 1 ? '' : 's'} left`}
    </small>;
}

export function RequestComposerInput({id, value, onChange, placeholder, maxLength, rows = 2,
    required = false, disabled = false, dir = 'auto', textareaRef, describedBy}: {
    id: string;
    value: string;
    onChange: (value: string) => void;
    placeholder: string;
    maxLength: number;
    rows?: number;
    required?: boolean;
    disabled?: boolean;
    dir?: 'auto' | 'ltr' | 'rtl';
    textareaRef?: Ref<HTMLTextAreaElement>;
    describedBy?: string;
}) {
    return <textarea enterKeyHint="enter" id={id} ref={textareaRef} dir={dir} rows={rows} maxLength={maxLength}
        value={value} required={required} disabled={disabled} placeholder={placeholder}
        aria-describedby={describedBy} onChange={event => onChange(event.currentTarget.value)}/>;
}
